import asyncio
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    ClassSeries,
    ClassSession,
    Membership,
    Participant,
    Rsvp,
    Tenant,
    User,
)
from app.security import create_access_token
from tests.test_sessions import add_class_type, add_session


def as_(two_tenants, studio, role):
    return two_tenants.headers(studio.users[role], studio.id)


async def list_members(client, two_tenants, studio, role):
    return await client.get("/members", headers=as_(two_tenants, studio, role))


async def set_role(client, two_tenants, studio, role, target, new_role):
    return await client.put(
        f"/members/{target}/role",
        json={"role": new_role},
        headers=as_(two_tenants, studio, role),
    )


async def role_of(db_session, studio, user_id):
    return await db_session.scalar(
        select(Membership.role).where(
            Membership.tenant_id == studio.id, Membership.user_id == user_id
        )
    )


# --- the list ---


async def test_an_owner_sees_everyone_with_their_emails(client, two_tenants):
    a = two_tenants.a

    response = await list_members(client, two_tenants, a, "owner")

    assert response.status_code == 200
    rows = response.json()
    assert [(r["name"], r["role"]) for r in rows] == [
        ("coach of studio-a", "coach"),
        ("member of studio-a", "member"),
        ("owner of studio-a", "owner"),
    ]
    assert rows[0]["email"] == "coach@studio-a.example.com"
    assert {r["user_id"] for r in rows} == {str(u) for u in a.users.values()}
    assert all(r["participant_id"] for r in rows)  # what a timeline opens by


async def test_a_coach_sees_the_same_people_without_emails(client, two_tenants):
    owner_view = (await list_members(client, two_tenants, two_tenants.a, "owner")).json()

    response = await list_members(client, two_tenants, two_tenants.a, "coach")

    assert response.status_code == 200
    assert [r["email"] for r in response.json()] == [None, None, None]
    assert [(r["user_id"], r["participant_id"]) for r in response.json()] == [
        (r["user_id"], r["participant_id"]) for r in owner_view
    ]
    assert "@" not in response.text


async def test_a_member_cannot_list_and_nobody_sees_another_studio(client, two_tenants):
    forbidden = await list_members(client, two_tenants, two_tenants.a, "member")
    assert (forbidden.status_code, forbidden.json()) == (403, {"detail": "insufficient_role"})

    ids = {
        r["user_id"]
        for r in (await list_members(client, two_tenants, two_tenants.a, "owner")).json()
    }
    assert not ids & {str(u) for u in two_tenants.b.users.values()}


async def test_listing_needs_a_login(client):
    assert (await client.get("/members")).status_code == 401


# --- the group and the last visit ---


async def participant_of(db_session, studio, user_id) -> Participant:
    return await db_session.scalar(
        select(Participant).where(
            Participant.tenant_id == studio.id, Participant.user_id == user_id
        )
    )


async def put_visit(db_session, studio, participant_id, days_ago, *, status=None, attended=True):
    """A class `days_ago` days ago and what is recorded about this person in it."""
    class_type = await add_class_type(db_session, studio)
    when = datetime.now(UTC) - timedelta(days=days_ago)
    session_id = await add_session(db_session, studio, class_type, when.isoformat())
    db_session.add(
        Rsvp(
            tenant_id=studio.id,
            session_id=session_id,
            participant_id=participant_id,
            status=status,
            attended=attended,
        )
    )
    await db_session.flush()
    return session_id, when


@pytest.mark.parametrize("role", ["owner", "coach"])
async def test_the_list_has_the_group_and_the_latest_class_they_came_to(
    client, two_tenants, db_session, role
):
    a = two_tenants.a
    person = await participant_of(db_session, a, a.users["member"])
    _, latest = await put_visit(db_session, a, person.id, 3)
    await put_visit(db_session, a, person.id, 10)

    rows = {r["name"]: r for r in (await list_members(client, two_tenants, a, role)).json()}

    assert len(rows) == 3  # nobody twice, and people with no visits are still listed
    member = rows["member of studio-a"]
    assert member["group_id"] == str(person.group_id)
    assert datetime.fromisoformat(member["last_visit"]) == latest
    assert rows["coach of studio-a"]["last_visit"] is None


async def test_only_marked_attendance_at_a_class_that_took_place_is_a_visit(
    client, two_tenants, db_session
):
    a = two_tenants.a
    person = await participant_of(db_session, a, a.users["member"])
    await put_visit(db_session, a, person.id, 1, status="going", attended=None)
    await put_visit(db_session, a, person.id, 2, status="going", attended=False)
    cancelled, _ = await put_visit(db_session, a, person.id, 3)
    (await db_session.get(ClassSession, cancelled)).status = "cancelled"
    await db_session.flush()

    rows = {r["name"]: r for r in (await list_members(client, two_tenants, a, "owner")).json()}

    assert rows["member of studio-a"]["last_visit"] is None


async def test_a_visit_to_another_studio_does_not_show_here(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b
    group = (await participant_of(db_session, b, b.users["member"])).group_id
    there = Participant(
        tenant_id=b.id, user_id=a.users["member"], name="Same person", group_id=group
    )
    db_session.add_all(
        [there, Membership(tenant_id=b.id, user_id=a.users["member"], role="member")]
    )
    await db_session.flush()
    await put_visit(db_session, b, there.id, 1)

    here = {r["user_id"]: r for r in (await list_members(client, two_tenants, a, "owner")).json()}
    other = {r["user_id"]: r for r in (await list_members(client, two_tenants, b, "owner")).json()}

    assert here[str(a.users["member"])]["last_visit"] is None
    assert other[str(a.users["member"])]["last_visit"] is not None


# --- changing a role ---


async def test_an_owner_changes_a_role_and_it_applies_at_once(client, two_tenants, db_session):
    a = two_tenants.a

    response = await set_role(client, two_tenants, a, "owner", a.users["member"], "coach")

    assert response.status_code == 200
    assert response.json()["role"] == "coach" and response.json()["name"] == "member of studio-a"
    assert await role_of(db_session, a, a.users["member"]) == "coach"
    # No new login needed: the very next request already sees the new role.
    assert (await list_members(client, two_tenants, a, "member")).status_code == 200


async def test_setting_the_role_someone_already_has_changes_nothing(
    client, two_tenants, db_session
):
    a = two_tenants.a

    response = await set_role(client, two_tenants, a, "owner", a.users["coach"], "coach")

    assert response.status_code == 200 and response.json()["role"] == "coach"


@pytest.mark.parametrize("role", ["coach", "member"])
async def test_only_an_owner_can_change_roles(client, two_tenants, db_session, role):
    a = two_tenants.a

    response = await set_role(client, two_tenants, a, role, a.users["member"], "owner")

    assert (response.status_code, response.json()) == (403, {"detail": "insufficient_role"})
    assert await role_of(db_session, a, a.users["member"]) == "member"


async def test_a_role_that_does_not_exist_is_rejected(client, two_tenants):
    a = two_tenants.a

    response = await set_role(client, two_tenants, a, "owner", a.users["member"], "head_coach")

    assert response.status_code == 422


async def test_someone_from_another_studio_is_not_found(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b

    response = await set_role(client, two_tenants, a, "owner", b.users["member"], "owner")

    assert (response.status_code, response.json()) == (404, {"detail": "member_not_found"})
    assert await role_of(db_session, b, b.users["member"]) == "member"


async def test_the_only_owner_cannot_be_demoted(client, two_tenants, db_session):
    a = two_tenants.a

    response = await set_role(client, two_tenants, a, "owner", a.users["owner"], "coach")

    assert (response.status_code, response.json()) == (409, {"detail": "last_owner"})
    assert await role_of(db_session, a, a.users["owner"]) == "owner"


async def test_ownership_can_be_handed_over(client, two_tenants, db_session):
    a = two_tenants.a

    promoted = await set_role(client, two_tenants, a, "owner", a.users["coach"], "owner")
    handed = await set_role(client, two_tenants, a, "owner", a.users["owner"], "coach")

    assert promoted.status_code == handed.status_code == 200
    assert await role_of(db_session, a, a.users["owner"]) == "coach"
    # The new owner is now in charge, and the old one no longer is.
    assert (await list_members(client, two_tenants, a, "coach")).json()[0]["email"] is not None
    again = await set_role(client, two_tenants, a, "owner", a.users["coach"], "coach")
    assert again.status_code == 403


# --- the coach rule ---


async def test_a_coach_with_an_upcoming_class_cannot_become_a_member(
    client, two_tenants, db_session
):
    a = two_tenants.a
    class_type = await add_class_type(db_session, a)
    when = (datetime.now(UTC) + timedelta(days=3)).isoformat()
    await add_session(db_session, a, class_type, when)

    response = await set_role(client, two_tenants, a, "owner", a.users["coach"], "member")

    assert (response.status_code, response.json()) == (
        409,
        {"detail": "coach_has_upcoming_classes"},
    )
    assert await role_of(db_session, a, a.users["coach"]) == "coach"


async def test_a_coach_with_only_past_classes_can_become_a_member(client, two_tenants, db_session):
    a = two_tenants.a
    class_type = await add_class_type(db_session, a)
    await add_session(
        db_session, a, class_type, (datetime.now(UTC) - timedelta(days=3)).isoformat()
    )

    response = await set_role(client, two_tenants, a, "owner", a.users["coach"], "member")

    assert response.status_code == 200


async def test_a_coach_of_a_running_series_cannot_become_a_member(client, two_tenants, db_session):
    a = two_tenants.a
    class_type = await add_class_type(db_session, a)
    db_session.add(
        ClassSeries(
            tenant_id=a.id,
            class_type_id=class_type,
            coach_id=a.users["coach"],
            weekday=1,
            start_time=time(18, 0),
            duration_minutes=60,
            first_date=date(2026, 1, 6),
        )
    )
    await db_session.flush()

    response = await set_role(client, two_tenants, a, "owner", a.users["coach"], "member")

    assert (response.status_code, response.json()) == (
        409,
        {"detail": "coach_has_upcoming_classes"},
    )


async def test_a_coach_of_an_ended_series_can_become_a_member(client, two_tenants, db_session):
    a = two_tenants.a
    class_type = await add_class_type(db_session, a)
    db_session.add(
        ClassSeries(
            tenant_id=a.id,
            class_type_id=class_type,
            coach_id=a.users["coach"],
            weekday=1,
            start_time=time(18, 0),
            duration_minutes=60,
            first_date=date(2025, 1, 7),
            last_date=date(2025, 6, 24),
        )
    )
    await db_session.flush()

    response = await set_role(client, two_tenants, a, "owner", a.users["coach"], "member")

    assert response.status_code == 200


# --- two owners at once, with real commits ---


async def test_two_owners_demoting_each_other_at_once_leave_one_owner(
    committed_engine, real_client
):
    async with AsyncSession(committed_engine) as db:
        tenant_id = await db.scalar(select(Tenant.id).where(Tenant.slug == "pilot-studio"))
        first = await db.scalar(select(User.id).where(User.email == "owner@example.com"))
        second = await db.scalar(select(User.id).where(User.email == "coach@example.com"))
        await db.execute(
            Membership.__table__.update()
            .where(Membership.tenant_id == tenant_id, Membership.user_id == second)
            .values(role="owner")
        )
        await db.commit()

    def demote(actor, target):
        return real_client.put(
            f"/members/{target}/role",
            json={"role": "coach"},
            headers={
                "Authorization": f"Bearer {create_access_token(actor)}",
                "X-Tenant-Id": str(tenant_id),
            },
        )

    one, two = await asyncio.gather(demote(first, second), demote(second, first))

    assert sorted([one.status_code, two.status_code]) == [200, 409]
    async with AsyncSession(committed_engine) as db:
        owners = await db.scalars(
            select(Membership.user_id).where(
                Membership.tenant_id == tenant_id, Membership.role == "owner"
            )
        )
        assert len(list(owners)) == 1  # never zero
