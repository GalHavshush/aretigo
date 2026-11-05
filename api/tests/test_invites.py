import re
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.config import get_settings
from app.models import Group, Invite, Tenant
from app.security import hash_refresh_token


async def group_of(db_session, studio) -> uuid.UUID:
    return await db_session.scalar(select(Group.id).where(Group.tenant_id == studio.id))


async def invites_of(db_session, studio) -> list[Invite]:
    return list(await db_session.scalars(select(Invite).where(Invite.tenant_id == studio.id)))


async def invite(client, two_tenants, db_session, email="new@example.com", role="member", **extra):
    """The studio A owner invites `email`; returns the response."""
    a = two_tenants.a
    body = {"email": email, "role": role, "group_id": str(await group_of(db_session, a))} | extra
    return await client.post(
        "/invites", json=body, headers=two_tenants.headers(a.users["owner"], a.id)
    )


def token_in(email) -> str:
    return re.search(r"token=([\w-]+)", email.body).group(1)


# --- creating ---


async def test_an_owner_invites_someone_and_the_email_carries_a_one_time_link(
    client, two_tenants, db_session, mailer
):
    response = await invite(client, two_tenants, db_session, role="coach")

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new@example.com" and body["role"] == "coach"
    assert "token" not in body and "token_hash" not in body
    (row,) = await invites_of(db_session, two_tenants.a)
    assert row.accepted_at is None and row.invited_by == two_tenants.a.users["owner"]
    expires = datetime.fromisoformat(body["expires_at"])
    assert abs(expires - (datetime.now(UTC) + timedelta(days=7))) < timedelta(minutes=1)
    (email,) = mailer.sent
    assert email.to == "new@example.com"
    assert "studio-a" in email.subject and "owner of studio-a" in email.subject
    assert "a coach" in email.body
    token = token_in(email)
    assert email.body.count("aretigo://invite?token=") == 1
    # Only the hash is stored: the token itself is nowhere in the row.
    assert row.token_hash == hash_refresh_token(token)
    assert token not in str(row.__dict__)


async def test_the_email_address_is_stored_lowercased(client, two_tenants, db_session, mailer):
    response = await invite(client, two_tenants, db_session, email="New.Person@Example.COM")

    assert response.status_code == 201
    assert response.json()["email"] == "new.person@example.com"
    assert mailer.sent[0].to == "new.person@example.com"


async def test_the_link_base_comes_from_the_settings(
    client, two_tenants, db_session, mailer, monkeypatch
):
    monkeypatch.setenv("INVITE_LINK_BASE", "https://app.example.com/join")
    get_settings.cache_clear()
    try:
        await invite(client, two_tenants, db_session)
    finally:
        get_settings.cache_clear()

    assert "https://app.example.com/join?token=" in mailer.sent[0].body


async def test_a_hebrew_studio_gets_a_hebrew_email(client, two_tenants, db_session, mailer):
    await db_session.execute(
        update(Tenant).where(Tenant.id == two_tenants.a.id).values(default_locale="he")
    )

    await invite(client, two_tenants, db_session, role="coach")

    (email,) = mailer.sent
    assert email.subject == "הזמנה להצטרף ל-studio-a"
    assert "מאמן/ת" in email.body and "aretigo://invite?token=" in email.body


async def test_a_studio_in_another_language_gets_english(client, two_tenants, db_session, mailer):
    await db_session.execute(
        update(Tenant).where(Tenant.id == two_tenants.a.id).values(default_locale="fr")
    )

    await invite(client, two_tenants, db_session)

    assert "invited you to" in mailer.sent[0].subject


# --- who may invite, and what is refused ---


@pytest.mark.parametrize("role", ["coach", "member"])
async def test_only_an_owner_can_invite(client, two_tenants, db_session, mailer, role):
    a = two_tenants.a
    body = {
        "email": "new@example.com",
        "role": "member",
        "group_id": str(await group_of(db_session, a)),
    }

    response = await client.post(
        "/invites", json=body, headers=two_tenants.headers(a.users[role], a.id)
    )

    assert response.status_code == 403
    assert mailer.sent == [] and await invites_of(db_session, a) == []


async def test_inviting_needs_a_login(client):
    response = await client.post(
        "/invites",
        json={"email": "a@example.com", "role": "member", "group_id": str(uuid.uuid4())},
    )

    assert response.status_code == 401


@pytest.mark.parametrize(
    "bad", [{"email": "not-an-email"}, {"role": "head_coach"}, {"group_id": "nope"}]
)
async def test_a_malformed_invite_is_refused(client, two_tenants, db_session, mailer, bad):
    response = await invite(client, two_tenants, db_session, **bad)

    assert response.status_code == 422
    assert mailer.sent == [] and await invites_of(db_session, two_tenants.a) == []


async def test_a_group_of_another_studio_is_refused(client, two_tenants, db_session, mailer):
    other = await group_of(db_session, two_tenants.b)

    response = await invite(client, two_tenants, db_session, group_id=str(other))

    assert response.status_code == 422 and response.json() == {"detail": "invalid_group"}
    assert mailer.sent == [] and await invites_of(db_session, two_tenants.a) == []


@pytest.mark.parametrize("email", ["member@studio-a.example.com", "MEMBER@Studio-A.example.com"])
async def test_someone_already_in_the_studio_cannot_be_invited(
    client, two_tenants, db_session, mailer, email
):
    response = await invite(client, two_tenants, db_session, email=email)

    assert response.status_code == 409 and response.json() == {"detail": "already_member"}
    assert mailer.sent == [] and await invites_of(db_session, two_tenants.a) == []


async def test_a_member_of_another_studio_can_be_invited(client, two_tenants, db_session, mailer):
    response = await invite(client, two_tenants, db_session, email="member@studio-b.example.com")

    assert response.status_code == 201


# --- resending, expiry, and failure ---


async def test_inviting_again_replaces_the_pending_invite(client, two_tenants, db_session, mailer):
    await invite(client, two_tenants, db_session, role="member")
    first_token = token_in(mailer.sent[0])

    response = await invite(client, two_tenants, db_session, role="coach")

    assert response.status_code == 201
    (row,) = await invites_of(db_session, two_tenants.a)  # still exactly one
    assert row.role == "coach"
    second_token = token_in(mailer.sent[1])
    assert second_token != first_token
    assert row.token_hash == hash_refresh_token(second_token)  # the old link no longer matches


async def test_an_expired_pending_invite_is_replaced_too(client, two_tenants, db_session, mailer):
    await invite(client, two_tenants, db_session)
    await db_session.execute(
        update(Invite).values(expires_at=datetime.now(UTC) - timedelta(days=1))
    )

    response = await invite(client, two_tenants, db_session)

    assert response.status_code == 201
    (row,) = await invites_of(db_session, two_tenants.a)
    assert row.expires_at > datetime.now(UTC)


async def test_an_accepted_invite_does_not_block_a_new_one(client, two_tenants, db_session, mailer):
    await invite(client, two_tenants, db_session)
    await db_session.execute(update(Invite).values(accepted_at=datetime.now(UTC)))

    response = await invite(client, two_tenants, db_session)

    assert response.status_code == 201
    assert len(await invites_of(db_session, two_tenants.a)) == 2


async def test_a_failed_send_keeps_no_invite_and_leaves_the_old_one_alone(
    client, two_tenants, db_session, mailer
):
    await invite(client, two_tenants, db_session)
    (before,) = await invites_of(db_session, two_tenants.a)
    old_hash = before.token_hash
    mailer.fail = True

    response = await invite(client, two_tenants, db_session, role="coach")

    assert response.status_code == 502 and response.json() == {"detail": "email_failed"}
    (after,) = await invites_of(db_session, two_tenants.a)
    assert after.token_hash == old_hash and after.role == "member"  # nothing changed


async def test_a_failed_first_send_keeps_nothing(client, two_tenants, db_session, mailer):
    mailer.fail = True

    response = await invite(client, two_tenants, db_session)

    assert response.status_code == 502
    assert await invites_of(db_session, two_tenants.a) == []


# --- what the database itself enforces ---


async def add_row(db_session, studio, group_id, email="x@example.com", accepted=False):
    db_session.add(
        Invite(
            tenant_id=studio.id,
            email=email,
            role="member",
            group_id=group_id,
            token_hash=uuid.uuid4().hex,
            expires_at=datetime.now(UTC) + timedelta(days=7),
            accepted_at=datetime.now(UTC) if accepted else None,
            invited_by=studio.users["owner"],
        )
    )
    await db_session.flush()


async def test_the_database_allows_one_pending_invite_per_studio_and_email(two_tenants, db_session):
    a = two_tenants.a
    group = await group_of(db_session, a)
    await add_row(db_session, a, group)

    with pytest.raises(IntegrityError, match="uq_invites_pending_tenant_email"):
        async with db_session.begin_nested():
            await add_row(db_session, a, group)

    await add_row(db_session, a, group, accepted=True)  # an accepted one is no longer pending
    await add_row(db_session, two_tenants.b, await group_of(db_session, two_tenants.b))  # elsewhere


async def test_the_database_refuses_a_group_of_another_studio(two_tenants, db_session):
    other = await group_of(db_session, two_tenants.b)

    with pytest.raises(IntegrityError, match="fk_invites_group_same_tenant"):
        async with db_session.begin_nested():
            await add_row(db_session, two_tenants.a, other)


async def test_the_database_refuses_an_unknown_role(two_tenants, db_session):
    a = two_tenants.a
    db_session.add(
        Invite(
            tenant_id=a.id,
            email="x@example.com",
            role="head_coach",
            group_id=await group_of(db_session, a),
            token_hash="h",
            expires_at=datetime.now(UTC),
            invited_by=a.users["owner"],
        )
    )

    with pytest.raises(IntegrityError, match="ck_invites_role"):
        async with db_session.begin_nested():
            await db_session.flush()
