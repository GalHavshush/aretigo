"""A member only sees the classes made for them: for everyone, for their group, or ones they already
have a plan or attendance for (so history and earlier bookings stay). Staff see every class."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import (
    ClassSession,
    ClassType,
    ClassTypeGroup,
    Group,
    Participant,
    Rsvp,
)

NOW = datetime.now(UTC)


async def a_group(db_session, studio, name) -> uuid.UUID:
    row = Group(tenant_id=studio.id, name=name)
    db_session.add(row)
    await db_session.flush()
    return row.id


async def a_class(db_session, studio, groups=(), days=1) -> uuid.UUID:
    """A session `days` from now whose class type is for these groups (none = everyone)."""
    class_type = ClassType(tenant_id=studio.id, name=f"class {uuid.uuid4()}")
    db_session.add(class_type)
    await db_session.flush()
    class_type_id = class_type.id
    for g in groups:
        db_session.add(ClassTypeGroup(tenant_id=studio.id, class_type_id=class_type_id, group_id=g))
    start = NOW + timedelta(days=days)
    row = ClassSession(
        tenant_id=studio.id,
        class_type_id=class_type_id,
        coach_id=studio.users["coach"],
        starts_at=start,
        ends_at=start + timedelta(hours=1),
    )
    db_session.add(row)
    await db_session.flush()
    return row.id


async def person(db_session, studio, role) -> Participant:
    return await db_session.scalar(
        select(Participant).where(
            Participant.tenant_id == studio.id, Participant.user_id == studio.users[role]
        )
    )


async def move_to(db_session, studio, role, group_id):
    (await person(db_session, studio, role)).group_id = group_id
    await db_session.flush()


def as_user(two_tenants, studio, role):
    return two_tenants.headers(studio.users[role], studio.id)


async def listed(client, two_tenants, studio, role) -> set[str]:
    response = await client.get(
        "/sessions",
        params={
            "from": (NOW - timedelta(days=30)).isoformat(),
            "to": (NOW + timedelta(days=30)).isoformat(),
        },
        headers=as_user(two_tenants, studio, role),
    )
    assert response.status_code == 200
    return {s["id"] for s in response.json()}


# --- the list ---


async def test_a_member_sees_classes_for_everyone_and_for_their_group_only(
    client, two_tenants, db_session
):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    adults = (await person(db_session, a, "member")).group_id  # the studio's starter group
    everyone = await a_class(db_session, a)
    for_adults = await a_class(db_session, a, [adults])
    for_kids = await a_class(db_session, a, [kids])
    for_both = await a_class(db_session, a, [kids, adults])

    seen = await listed(client, two_tenants, a, "member")

    assert seen == {str(everyone), str(for_adults), str(for_both)}
    assert str(for_kids) not in seen


async def test_a_member_who_moves_group_sees_the_other_groups_classes(
    client, two_tenants, db_session
):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    adults = (await person(db_session, a, "member")).group_id
    for_adults = await a_class(db_session, a, [adults])
    for_kids = await a_class(db_session, a, [kids])
    await move_to(db_session, a, "member", kids)

    seen = await listed(client, two_tenants, a, "member")

    assert seen == {str(for_kids)}
    assert str(for_adults) not in seen


async def test_coaches_and_owners_see_every_class(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    mine = await a_class(db_session, a, [kids])
    everyone = await a_class(db_session, a)

    for role in ("coach", "owner"):
        assert await listed(client, two_tenants, a, role) == {str(mine), str(everyone)}


async def test_a_class_stays_visible_when_the_member_already_has_a_plan_or_attendance(
    client, two_tenants, db_session
):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    me = await person(db_session, a, "member")
    me_id = me.id
    planned = await a_class(db_session, a, [kids], days=2)  # booked before they changed groups
    attended = await a_class(db_session, a, [kids], days=-2)  # history
    hidden = await a_class(db_session, a, [kids])
    db_session.add(Rsvp(tenant_id=a.id, session_id=planned, participant_id=me_id, status="going"))
    db_session.add(Rsvp(tenant_id=a.id, session_id=attended, participant_id=me_id, attended=True))
    await db_session.flush()

    seen = await listed(client, two_tenants, a, "member")

    assert {str(planned), str(attended)} <= seen
    assert str(hidden) not in seen


async def test_someone_elses_plan_does_not_make_a_class_visible(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    coach = await person(db_session, a, "coach")
    coach_id = coach.id
    sid = await a_class(db_session, a, [kids])
    db_session.add(Rsvp(tenant_id=a.id, session_id=sid, participant_id=coach_id, status="going"))
    await db_session.flush()

    assert str(sid) not in await listed(client, two_tenants, a, "member")


async def test_another_studios_classes_never_appear(client, two_tenants, db_session):
    other = await a_class(db_session, two_tenants.b)

    assert str(other) not in await listed(client, two_tenants, two_tenants.a, "member")


# --- one class ---


async def test_a_class_for_another_group_is_not_found_like_a_missing_one(
    client, two_tenants, db_session
):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    sid = await a_class(db_session, a, [kids])
    headers = as_user(two_tenants, a, "member")

    hidden = await client.get(f"/sessions/{sid}", headers=headers)
    missing = await client.get(f"/sessions/{uuid.uuid4()}", headers=headers)
    staff = await client.get(f"/sessions/{sid}", headers=as_user(two_tenants, a, "coach"))

    assert hidden.status_code == missing.status_code == 404
    assert hidden.json() == missing.json() == {"detail": "session_not_found"}
    assert staff.status_code == 200


async def test_a_class_for_everyone_or_my_group_opens(client, two_tenants, db_session):
    a = two_tenants.a
    adults = (await person(db_session, a, "member")).group_id
    headers = as_user(two_tenants, a, "member")

    for groups in ((), (adults,)):
        sid = await a_class(db_session, a, groups)
        assert (await client.get(f"/sessions/{sid}", headers=headers)).status_code == 200


# --- planning and checking in ---


async def test_a_member_cannot_start_a_plan_for_a_class_outside_their_groups(
    client, two_tenants, db_session
):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    sid = await a_class(db_session, a, [kids])

    response = await client.put(
        f"/sessions/{sid}/rsvp",
        json={"status": "going"},
        headers=as_user(two_tenants, a, "member"),
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "session_not_found"}


async def test_a_booking_made_before_changing_groups_can_still_be_changed(
    client, two_tenants, db_session
):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    me_id = (await person(db_session, a, "member")).id
    sid = await a_class(db_session, a, [kids])
    db_session.add(Rsvp(tenant_id=a.id, session_id=sid, participant_id=me_id, status="going"))
    await db_session.flush()

    response = await client.put(
        f"/sessions/{sid}/rsvp",
        json={"status": "not_going"},
        headers=as_user(two_tenants, a, "member"),
    )

    assert response.status_code == 200
    assert response.json()["status"] == "not_going"


async def test_a_member_cannot_check_in_to_a_class_outside_their_groups(
    client, two_tenants, db_session
):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    sid = await a_class(db_session, a, [kids], days=0)

    response = await client.post(
        f"/sessions/{sid}/attendance",
        json={"attended": True},
        headers=as_user(two_tenants, a, "member"),
    )

    assert response.status_code == 404
    assert response.json() == {"detail": "session_not_found"}


async def test_staff_can_plan_for_any_class(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await a_group(db_session, a, "Kids")
    sid = await a_class(db_session, a, [kids])

    response = await client.put(
        f"/sessions/{sid}/rsvp",
        json={"status": "going"},
        headers=as_user(two_tenants, a, "coach"),
    )

    assert response.status_code == 200
