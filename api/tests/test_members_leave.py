"""Leaving a studio (step 56): the person erases themselves with the same clean-up as removal."""

from datetime import timedelta

from sqlalchemy import select

from app.models import ParticipantNote
from tests.test_account_deletion import a_session, note, participants_of, rsvp, user_row
from tests.test_members import as_
from tests.test_members_remove import membership_count, participant_row


async def leave(client, two_tenants, studio, role):
    return await client.delete("/members/me", headers=as_(two_tenants, studio, role))


async def test_a_member_leaves_and_is_treated_as_a_deleted_user_here(
    client, two_tenants, db_session
):
    a = two_tenants.a
    member = a.users["member"]
    [maya] = await participants_of(db_session, member)
    sid = await a_session(db_session, a, starts_in=timedelta(days=3))
    await rsvp(db_session, a, sid, maya)
    await note(db_session, a, sid, maya, body="about Maya")

    response = await leave(client, two_tenants, a, "member")

    assert response.status_code == 204 and response.content == b""
    assert await membership_count(db_session, a, member) == 0
    participant = await participant_row(db_session, maya)
    assert participant.name == "Deleted user" and participant.user_id is None
    assert list(await db_session.scalars(select(ParticipantNote.body))) == []
    # The account is untouched, and the next request in this studio is refused.
    assert (await user_row(db_session, member)).deleted_at is None
    gone = await client.get("/groups", headers=as_(two_tenants, a, "member"))
    assert (gone.status_code, gone.json()) == (403, {"detail": "not_a_member"})


async def test_their_other_studio_is_untouched(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b
    await leave(client, two_tenants, a, "member")

    assert await membership_count(db_session, b, b.users["member"]) == 1


async def test_a_coach_without_upcoming_classes_can_leave(client, two_tenants):
    assert (await leave(client, two_tenants, two_tenants.a, "coach")).status_code == 204


async def test_a_coach_with_an_upcoming_class_cannot_leave(client, two_tenants, db_session):
    a = two_tenants.a
    await a_session(db_session, a, starts_in=timedelta(days=3))

    response = await leave(client, two_tenants, a, "coach")

    assert (response.status_code, response.json()) == (
        409,
        {"detail": "coach_has_upcoming_classes"},
    )
    assert await membership_count(db_session, a, a.users["coach"]) == 1


async def test_the_only_owner_cannot_leave(client, two_tenants, db_session):
    a = two_tenants.a

    response = await leave(client, two_tenants, a, "owner")

    assert (response.status_code, response.json()) == (409, {"detail": "last_owner"})
    assert await membership_count(db_session, a, a.users["owner"]) == 1


async def test_an_owner_can_leave_once_another_owner_exists(client, two_tenants):
    a = two_tenants.a
    await client.put(
        f"/members/{a.users['coach']}/role",
        json={"role": "owner"},
        headers=as_(two_tenants, a, "owner"),
    )

    assert (await leave(client, two_tenants, a, "owner")).status_code == 204


async def test_leaving_needs_a_login(client):
    assert (await client.delete("/members/me")).status_code == 401
