import asyncio
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    Group,
    Membership,
    Participant,
    ParticipantNote,
    Rsvp,
    Tenant,
    User,
)
from app.security import create_access_token
from tests.test_account_deletion import (
    PASSWORD,
    a_session,
    delete_me,
    login,
    note,
    participants_of,
    rsvp,
    user_row,
    with_password,
)
from tests.test_invite_accept import accept, invited_token
from tests.test_members import as_


async def remove(client, two_tenants, studio, actor_role, target):
    return await client.delete(f"/members/{target}", headers=as_(two_tenants, studio, actor_role))


async def membership_count(db_session, studio, user_id) -> int:
    return await db_session.scalar(
        select(func.count())
        .select_from(Membership)
        .where(Membership.tenant_id == studio.id, Membership.user_id == user_id)
    )


async def participant_row(db_session, participant_id) -> Participant:
    return await db_session.scalar(
        select(Participant)
        .where(Participant.id == participant_id)
        .execution_options(populate_existing=True)
    )


# --- what removal does ---


async def test_the_person_is_treated_as_a_deleted_user_in_this_studio(
    client, two_tenants, db_session
):
    a = two_tenants.a
    member = a.users["member"]
    [maya] = await participants_of(db_session, member)
    user_before = await user_row(db_session, member)
    email, name = user_before.email, user_before.name

    response = await remove(client, two_tenants, a, "owner", member)

    assert response.status_code == 204 and response.content == b""
    assert await membership_count(db_session, a, member) == 0
    participant = await participant_row(db_session, maya)
    assert participant.name == "Deleted user" and participant.user_id is None
    assert participant.removed_at is not None and participant.tenant_id == a.id
    # The account itself is untouched: it is only this studio they are gone from.
    user_after = await user_row(db_session, member)
    assert (user_after.email, user_after.name, user_after.deleted_at) == (email, name, None)
    # Their next request is already refused: the role is read from the membership every time.
    gone = await client.get("/groups", headers=as_(two_tenants, a, "member"))
    assert (gone.status_code, gone.json()) == (403, {"detail": "not_a_member"})


async def test_notes_about_them_are_erased_and_other_notes_stay(client, two_tenants, db_session):
    a = two_tenants.a
    member = a.users["member"]
    [maya] = await participants_of(db_session, member)
    cody = await db_session.scalar(
        select(Participant.id).where(Participant.user_id == a.users["coach"])
    )
    sid = await a_session(db_session, a)
    await note(db_session, a, sid, maya, body="about Maya")
    await note(db_session, a, sid, cody, body="about Cody")

    await remove(client, two_tenants, a, "owner", member)

    bodies = list(await db_session.scalars(select(ParticipantNote.body)))
    assert bodies == ["about Cody"]


async def test_upcoming_bookings_go_the_past_stays_and_the_waitlist_moves_up(
    client, two_tenants, db_session
):
    a = two_tenants.a
    (await db_session.get(Tenant, a.id)).modules = ["booking"]
    [maya] = await participants_of(db_session, a.users["member"])
    cody = await db_session.scalar(
        select(Participant.id).where(Participant.user_id == a.users["coach"])
    )
    past = await a_session(db_session, a, starts_in=timedelta(days=-3))
    soon = await a_session(db_session, a, starts_in=timedelta(days=3), mode="booking", capacity=1)
    await rsvp(db_session, a, past, maya, attended=True)
    await rsvp(db_session, a, soon, maya, status="going")  # the only seat
    await rsvp(db_session, a, soon, cody, status="waitlist", waitlisted_at=datetime.now(UTC))

    await remove(client, two_tenants, a, "owner", a.users["member"])

    mine = set(await db_session.scalars(select(Rsvp.session_id).where(Rsvp.participant_id == maya)))
    assert mine == {past}  # the history of a class that happened stays, anonymously
    seat = await db_session.scalar(
        select(Rsvp.status)
        .where(Rsvp.session_id == soon, Rsvp.participant_id == cody)
        .execution_options(populate_existing=True)
    )
    assert seat == "going"


async def test_nothing_in_their_other_studio_changes(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b
    member = a.users["member"]
    group_b = await db_session.scalar(select(Group.id).where(Group.tenant_id == b.id))
    db_session.add(Membership(tenant_id=b.id, user_id=member, role="member"))
    elsewhere = Participant(tenant_id=b.id, user_id=member, name="Maya in B", group_id=group_b)
    db_session.add(elsewhere)
    await db_session.flush()
    upcoming = await a_session(db_session, b, starts_in=timedelta(days=4))
    await rsvp(db_session, b, upcoming, elsewhere.id)
    await note(db_session, b, upcoming, elsewhere.id, body="about Maya in B")
    elsewhere_id = elsewhere.id

    await remove(client, two_tenants, a, "owner", member)

    assert await membership_count(db_session, b, member) == 1
    kept = await participant_row(db_session, elsewhere_id)
    assert (kept.name, kept.user_id, kept.removed_at) == ("Maya in B", member, None)
    assert (
        await db_session.scalar(
            select(func.count()).select_from(Rsvp).where(Rsvp.participant_id == elsewhere_id)
        )
        == 1
    )
    assert "about Maya in B" in set(await db_session.scalars(select(ParticipantNote.body)))


async def test_a_removed_person_leaves_the_search_and_the_members_list(
    client, two_tenants, db_session
):
    a = two_tenants.a
    member = a.users["member"]

    await remove(client, two_tenants, a, "owner", member)

    hits = await client.get("/participants", params={"q": ""}, headers=as_(two_tenants, a, "coach"))
    assert {h["name"] for h in hits.json()} == {"owner of studio-a", "coach of studio-a"}
    listed = await client.get("/members", headers=as_(two_tenants, a, "owner"))
    assert str(member) not in {m["user_id"] for m in listed.json()}


# --- coming back, and deleting the account afterwards ---


async def test_inviting_them_again_makes_a_new_participant_with_no_history(
    client, two_tenants, db_session, mailer
):
    a = two_tenants.a
    member, email = await with_password(db_session, a, "member")
    [old] = await participants_of(db_session, member)
    past = await a_session(db_session, a, starts_in=timedelta(days=-3))
    await rsvp(db_session, a, past, old, attended=True)
    await remove(client, two_tenants, a, "owner", member)

    token = await invited_token(client, two_tenants, db_session, mailer, email=email)
    response = await accept(client, token, password=PASSWORD)

    assert response.status_code == 200
    [fresh] = await participants_of(db_session, member)
    assert fresh != old
    row = await participant_row(db_session, fresh)
    assert row.removed_at is None and row.name != "Deleted user"
    history = set(
        await db_session.scalars(select(Rsvp.session_id).where(Rsvp.participant_id == fresh))
    )
    assert history == set()  # the old attendance stays with the old, anonymous participant
    assert (await participant_row(db_session, old)).name == "Deleted user"


async def test_deleting_the_account_later_finds_nothing_left_in_the_removed_studio(
    client, two_tenants, db_session
):
    a = two_tenants.a
    member, email = await with_password(db_session, a, "member")
    [maya] = await participants_of(db_session, member)
    sid = await a_session(db_session, a)
    await note(db_session, a, sid, maya, body="health detail")
    await remove(client, two_tenants, a, "owner", member)
    access, _ = await login(client, email)

    response = await delete_me(client, access)

    assert response.status_code == 204
    assert list(await db_session.scalars(select(ParticipantNote.body))) == []
    row = await participant_row(db_session, maya)
    assert (row.name, row.user_id) == ("Deleted user", None)  # nothing about them, nowhere


# --- the rules ---


async def test_only_an_owner_can_remove_someone(client, two_tenants, db_session):
    a = two_tenants.a
    for role in ("coach", "member"):
        response = await remove(client, two_tenants, a, role, a.users["member"])

        assert (response.status_code, response.json()) == (403, {"detail": "insufficient_role"})
    assert await membership_count(db_session, a, a.users["member"]) == 1


async def test_you_cannot_remove_yourself(client, two_tenants, db_session):
    a = two_tenants.a

    response = await remove(client, two_tenants, a, "owner", a.users["owner"])

    assert (response.status_code, response.json()) == (409, {"detail": "cannot_remove_yourself"})
    assert await membership_count(db_session, a, a.users["owner"]) == 1


async def test_someone_who_is_not_in_this_studio_is_not_found(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b

    response = await remove(client, two_tenants, a, "owner", b.users["member"])

    assert (response.status_code, response.json()) == (404, {"detail": "member_not_found"})
    assert await membership_count(db_session, b, b.users["member"]) == 1


async def test_removing_twice_is_not_found_the_second_time(client, two_tenants, db_session):
    a = two_tenants.a
    await remove(client, two_tenants, a, "owner", a.users["member"])

    again = await remove(client, two_tenants, a, "owner", a.users["member"])

    assert (again.status_code, again.json()) == (404, {"detail": "member_not_found"})


async def test_an_owner_can_remove_another_owner(client, two_tenants, db_session):
    a = two_tenants.a
    await client.put(
        f"/members/{a.users['coach']}/role",
        json={"role": "owner"},
        headers=as_(two_tenants, a, "owner"),
    )

    response = await remove(client, two_tenants, a, "owner", a.users["coach"])

    assert response.status_code == 204


async def test_a_coach_with_an_upcoming_class_cannot_be_removed(client, two_tenants, db_session):
    a = two_tenants.a
    await a_session(db_session, a, starts_in=timedelta(days=3))

    response = await remove(client, two_tenants, a, "owner", a.users["coach"])

    assert (response.status_code, response.json()) == (
        409,
        {"detail": "coach_has_upcoming_classes"},
    )
    assert await membership_count(db_session, a, a.users["coach"]) == 1


async def test_a_coach_with_only_past_classes_can_be_removed_and_their_notes_stay(
    client, two_tenants, db_session
):
    a = two_tenants.a
    [maya] = await participants_of(db_session, a.users["member"])
    sid = await a_session(db_session, a, starts_in=timedelta(days=-3))
    await note(db_session, a, sid, maya, body="written by the coach")

    response = await remove(client, two_tenants, a, "owner", a.users["coach"])

    assert response.status_code == 204
    # What they wrote is the studio's coaching record: it stays, under their name.
    assert list(await db_session.scalars(select(ParticipantNote.body))) == ["written by the coach"]


async def test_removing_needs_a_login(client, two_tenants):
    assert (await client.delete(f"/members/{two_tenants.a.users['member']}")).status_code == 401


# --- two owners at once, with real commits ---


async def test_two_owners_removing_each_other_at_once_leave_one_owner(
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

    def drop(actor, target):
        return real_client.delete(
            f"/members/{target}",
            headers={
                "Authorization": f"Bearer {create_access_token(actor)}",
                "X-Tenant-Id": str(tenant_id),
            },
        )

    one, two = await asyncio.gather(drop(first, second), drop(second, first))

    assert sorted([one.status_code, two.status_code]) == [204, 409]
    async with AsyncSession(committed_engine) as db:
        owners = await db.scalars(
            select(Membership.user_id).where(
                Membership.tenant_id == tenant_id, Membership.role == "owner"
            )
        )
        assert len(list(owners)) == 1  # never zero
