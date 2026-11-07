"""Inviting a walk-in: the account takes over the walk-in's participant, so the history stays
(step 57b)."""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select

from app.models import Invite, Membership, Participant, ParticipantNote, Rsvp, User
from app.security import hash_password
from tests.test_invite_accept import accept, user_named
from tests.test_invites import group_of, invite, token_in
from tests.test_notes import a_session


async def walk_in(db_session, studio, name="Dana Walk", email=None) -> Participant:
    row = Participant(
        tenant_id=studio.id, name=name, email=email, group_id=await group_of(db_session, studio)
    )
    db_session.add(row)
    await db_session.flush()
    return row


async def invite_walk_in(client, two_tenants, db_session, person, **body):
    a = two_tenants.a
    await db_session.refresh(person)  # an earlier request committed and expired it
    return await client.post(
        "/invites",
        json={"participant_id": str(person.id)} | body,
        headers=two_tenants.headers(a.users["owner"], a.id),
    )


async def with_history(db_session, studio, person) -> uuid.UUID:
    """A class the walk-in attended and a shared and a private... one note about them."""
    sid = await a_session(db_session, studio)
    db_session.add_all(
        [
            Rsvp(
                tenant_id=studio.id,
                session_id=sid,
                participant_id=person.id,
                status="going",
                attended=True,
            ),
            ParticipantNote(
                tenant_id=studio.id,
                participant_id=person.id,
                session_id=sid,
                author_id=studio.users["coach"],
                body="Good start.",
                shared_with_member=True,
            ),
        ]
    )
    await db_session.flush()
    return sid


async def count(db_session, model, **where) -> int:
    return await db_session.scalar(select(func.count()).select_from(model).filter_by(**where))


# --- creating ---


async def test_the_stored_email_is_used_and_role_and_group_come_from_the_walk_in(
    client, two_tenants, db_session, mailer
):
    person = await walk_in(db_session, two_tenants.a, email="dana@example.com")

    response = await invite_walk_in(
        client, two_tenants, db_session, person, role="owner"
    )  # role is ignored

    assert response.status_code == 201
    body = response.json()
    await db_session.refresh(person)
    assert (body["email"], body["role"], body["participant_id"]) == (
        "dana@example.com",
        "member",
        str(person.id),
    )
    await db_session.refresh(person)
    assert body["group_id"] == str(person.group_id)
    assert mailer.sent[-1].to == "dana@example.com"


async def test_an_email_in_the_request_wins(client, two_tenants, db_session, mailer):
    person = await walk_in(db_session, two_tenants.a, email="old@example.com")

    response = await invite_walk_in(
        client, two_tenants, db_session, person, email="Other@Example.com"
    )

    assert response.json()["email"] == "other@example.com"


async def test_no_email_anywhere_is_refused(client, two_tenants, db_session):
    person = await walk_in(db_session, two_tenants.a)

    response = await invite_walk_in(client, two_tenants, db_session, person)

    assert (response.status_code, response.json()) == (422, {"detail": "email_required"})


async def test_without_a_walk_in_the_three_fields_are_still_required(client, two_tenants):
    a = two_tenants.a
    response = await client.post(
        "/invites",
        json={"email": "x@example.com"},
        headers=two_tenants.headers(a.users["owner"], a.id),
    )

    assert response.status_code == 422


async def test_only_a_walk_in_of_this_studio_can_be_invited(client, two_tenants, db_session):
    a = two_tenants.a
    account = await db_session.scalar(
        select(Participant).where(Participant.user_id == a.users["member"])
    )
    foreign = await walk_in(db_session, two_tenants.b, email="f@example.com")
    removed = await walk_in(db_session, a, email="r@example.com")
    removed.removed_at = datetime.now(UTC)

    for target in (account, foreign, removed):
        response = await invite_walk_in(
            client, two_tenants, db_session, target, email="x@example.com"
        )
        assert (response.status_code, response.json()) == (404, {"detail": "participant_not_found"})


async def test_inviting_the_same_walk_in_again_replaces_its_link(
    client, two_tenants, db_session, mailer
):
    person = await walk_in(db_session, two_tenants.a)
    pid = person.id
    await invite_walk_in(client, two_tenants, db_session, person, email="one@example.com")
    first = token_in(mailer.sent[-1])

    await invite_walk_in(client, two_tenants, db_session, person, email="two@example.com")

    assert await count(db_session, Invite, participant_id=pid, accepted_at=None) == 1
    assert (await accept(client, first, name="X")).status_code == 404


# --- accepting ---


async def test_a_new_account_takes_over_the_walk_ins_history(
    client, two_tenants, db_session, mailer
):
    a = two_tenants.a
    person = await walk_in(db_session, a, name="Dana Walk", email="dana@example.com")
    sid = await with_history(db_session, a, person)
    participants_before = await count(db_session, Participant, tenant_id=a.id)
    await invite_walk_in(client, two_tenants, db_session, person)

    response = await accept(client, token_in(mailer.sent[-1]), name="Dana Levi")

    assert response.status_code == 200
    user = await user_named(db_session, "dana@example.com")
    await db_session.refresh(person)
    assert (person.user_id, person.name, person.email) == (user.id, "Dana Walk", None)
    assert await count(db_session, Participant, tenant_id=a.id) == participants_before
    assert await count(db_session, Membership, tenant_id=a.id, user_id=user.id, role="member") == 1
    assert await count(db_session, Rsvp, participant_id=person.id, session_id=sid) == 1
    assert await count(db_session, ParticipantNote, participant_id=person.id) == 1


async def test_an_existing_account_with_another_email_is_linked_too(
    client, two_tenants, db_session, mailer
):
    a = two_tenants.a
    user = User(
        email="has@account.com", name="Has Account", password_hash=hash_password("Old-pass-1!x")
    )
    db_session.add(user)
    person = await walk_in(db_session, a, email="dana@example.com")
    await db_session.flush()
    user_id = user.id
    await with_history(db_session, a, person)
    await invite_walk_in(client, two_tenants, db_session, person, email="has@account.com")

    response = await accept(client, token_in(mailer.sent[-1]), password="Old-pass-1!x")

    assert response.status_code == 200
    await db_session.refresh(person)
    assert person.user_id == user_id


async def test_a_walk_in_taken_over_meanwhile_kills_the_link(
    client, two_tenants, db_session, mailer
):
    person = await walk_in(db_session, two_tenants.a, email="dana@example.com")
    await invite_walk_in(client, two_tenants, db_session, person)
    person.removed_at = datetime.now(UTC)  # an owner removed them before they accepted
    await db_session.flush()

    response = await accept(client, token_in(mailer.sent[-1]), name="Dana")

    assert (response.status_code, response.json()) == (404, {"detail": "invite_not_found"})
    assert await user_named(db_session, "dana@example.com") is None


async def test_an_invite_without_a_walk_in_still_makes_a_new_participant(
    client, two_tenants, db_session, mailer
):
    before = await count(db_session, Participant, tenant_id=two_tenants.a.id)
    await invite(client, two_tenants, db_session)

    await accept(client, token_in(mailer.sent[-1]), name="Nina")

    assert await count(db_session, Participant, tenant_id=two_tenants.a.id) == before + 1
