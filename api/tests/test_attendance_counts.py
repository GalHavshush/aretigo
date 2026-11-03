"""GET /attendance-counts: per class, how many planned to come and how many actually did."""

import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app.models import ClassSession, ClassType, Participant, Rsvp

NOW = datetime.now(UTC)


async def a_class(db_session, studio, *, coach_role="coach", hours_ago=24, status="scheduled"):
    class_type = ClassType(tenant_id=studio.id, name=f"class {uuid.uuid4()}")
    db_session.add(class_type)
    await db_session.flush()
    start = NOW - timedelta(hours=hours_ago)
    row = ClassSession(
        tenant_id=studio.id,
        class_type_id=class_type.id,
        coach_id=studio.users[coach_role],
        starts_at=start,
        ends_at=start + timedelta(hours=1),
        status=status,
    )
    db_session.add(row)
    await db_session.flush()
    return row.id


async def people(db_session, studio) -> list[uuid.UUID]:
    """The studio's three participants (owner, coach, member)."""
    return list(
        await db_session.scalars(
            select(Participant.id)
            .where(Participant.tenant_id == studio.id)
            .order_by(Participant.id)
        )
    )


async def mark(db_session, studio, session_id, person, *, status=None, attended=None):
    db_session.add(
        Rsvp(
            session_id=session_id,
            participant_id=person,
            tenant_id=studio.id,
            status=status,
            attended=attended,
            waitlisted_at=NOW if status == "waitlist" else None,
        )
    )
    await db_session.flush()


async def ask(client, two_tenants, studio, role, **params):
    params = {
        "from": (NOW - timedelta(days=30)).isoformat(),
        "to": (NOW + timedelta(days=30)).isoformat(),
        **params,
    }
    return await client.get(
        "/attendance-counts",
        params=params,
        headers=two_tenants.headers(studio.users[role], studio.id),
    )


# --- who may ask ---


async def test_a_member_cannot_read_the_counts(client, two_tenants):
    response = await ask(client, two_tenants, two_tenants.a, "member")

    assert response.status_code == 403
    assert response.json() == {"detail": "insufficient_role"}


async def test_the_counts_need_a_login(client):
    response = await client.get("/attendance-counts", params={"from": "x", "to": "y"})

    assert response.status_code == 401


# --- the numbers ---


async def test_a_class_counts_its_plans_and_what_happened(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await a_class(db_session, a)
    owner, coach, member = await people(db_session, a)
    await mark(db_session, a, sid, owner, status="going", attended=True)  # planned, came
    await mark(db_session, a, sid, coach, status="going", attended=False)  # planned, did not
    await mark(db_session, a, sid, member, status="maybe")

    (row,) = (await ask(client, two_tenants, a, "owner")).json()

    assert row["session_id"] == str(sid)
    assert {k: row[k] for k in row if k not in ("session_id", "starts_at")} == {
        "going": 2,
        "maybe": 1,
        "waitlist": 0,
        "came": 1,
        "didnt_show": 1,
        "not_marked": 0,
    }


async def test_someone_who_planned_to_go_and_was_never_marked_is_not_a_no_show(
    client, two_tenants, db_session
):
    a = two_tenants.a
    sid = await a_class(db_session, a)
    owner, *_ = await people(db_session, a)
    await mark(db_session, a, sid, owner, status="going")

    (row,) = (await ask(client, two_tenants, a, "owner")).json()

    assert (row["not_marked"], row["didnt_show"], row["came"]) == (1, 0, 0)


async def test_someone_who_came_without_a_plan_counts_as_came_only(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await a_class(db_session, a)
    owner, *_ = await people(db_session, a)
    await mark(db_session, a, sid, owner, status=None, attended=True)

    (row,) = (await ask(client, two_tenants, a, "owner")).json()

    assert (row["going"], row["came"], row["not_marked"]) == (0, 1, 0)


async def test_a_waiting_person_is_counted_as_waiting(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await a_class(db_session, a, hours_ago=-3)
    owner, *_ = await people(db_session, a)
    await mark(db_session, a, sid, owner, status="waitlist")

    (row,) = (await ask(client, two_tenants, a, "owner")).json()

    assert (row["waitlist"], row["going"]) == (1, 0)


async def test_a_class_nobody_booked_still_has_a_row_of_zeros(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await a_class(db_session, a)

    (row,) = (await ask(client, two_tenants, a, "owner")).json()

    assert row["session_id"] == str(sid)
    assert [row[k] for k in ("going", "maybe", "waitlist", "came", "didnt_show", "not_marked")] == [
        0
    ] * 6


async def test_classes_come_earliest_first(client, two_tenants, db_session):
    a = two_tenants.a
    later = await a_class(db_session, a, hours_ago=2)
    earlier = await a_class(db_session, a, hours_ago=48)

    rows = (await ask(client, two_tenants, a, "owner")).json()

    assert [r["session_id"] for r in rows] == [str(earlier), str(later)]


# --- which classes ---


async def test_a_coach_gets_only_their_own_classes_and_an_owner_gets_all(
    client, two_tenants, db_session
):
    a = two_tenants.a
    mine = await a_class(db_session, a, coach_role="coach")
    other = await a_class(db_session, a, coach_role="owner")

    coach_rows = (await ask(client, two_tenants, a, "coach")).json()
    owner_rows = (await ask(client, two_tenants, a, "owner")).json()

    assert [r["session_id"] for r in coach_rows] == [str(mine)]
    assert {r["session_id"] for r in owner_rows} == {str(mine), str(other)}


async def test_cancelled_classes_are_left_out(client, two_tenants, db_session):
    a = two_tenants.a
    await a_class(db_session, a, status="cancelled")

    assert (await ask(client, two_tenants, a, "owner")).json() == []


async def test_another_studios_classes_are_never_counted(client, two_tenants, db_session):
    await a_class(db_session, two_tenants.b)

    assert (await ask(client, two_tenants, two_tenants.a, "owner")).json() == []


async def test_only_classes_starting_inside_the_range_are_counted(client, two_tenants, db_session):
    a = two_tenants.a
    inside = await a_class(db_session, a, hours_ago=5)
    await a_class(db_session, a, hours_ago=100)

    rows = (
        await ask(
            client,
            two_tenants,
            a,
            "owner",
            **{"from": (NOW - timedelta(hours=10)).isoformat(), "to": NOW.isoformat()},
        )
    ).json()

    assert [r["session_id"] for r in rows] == [str(inside)]


# --- the range ---


async def test_a_range_that_ends_before_it_starts_is_refused(client, two_tenants):
    response = await ask(
        client,
        two_tenants,
        two_tenants.a,
        "owner",
        **{"from": NOW.isoformat(), "to": (NOW - timedelta(days=1)).isoformat()},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "invalid_range"}


async def test_a_range_longer_than_62_days_is_refused(client, two_tenants):
    response = await ask(
        client,
        two_tenants,
        two_tenants.a,
        "owner",
        **{"from": NOW.isoformat(), "to": (NOW + timedelta(days=63)).isoformat()},
    )

    assert response.status_code == 422
    assert response.json() == {"detail": "range_too_long"}
