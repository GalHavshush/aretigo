import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Group, Invite, Membership, Participant, RefreshToken, Tenant, User
from app.security import hash_password, hash_refresh_token, verify_password
from tests.test_invites import invite, token_in

GOOD = "A-fine-long-password-1"


async def accept(client, token, **fields):
    body = {"token": token, "password": GOOD, "legal_version": get_settings().legal_version}
    return await client.post("/invites/accept", json=body | fields)


async def invited_token(client, two_tenants, db_session, mailer, **kwargs) -> str:
    response = await invite(client, two_tenants, db_session, **kwargs)
    assert response.status_code == 201
    return token_in(mailer.sent[-1])


async def user_named(db_session, email) -> User | None:
    return await db_session.scalar(select(User).where(User.email == email))


async def nothing_joined(db_session, studio, email):
    assert await user_named(db_session, email) is None or (
        await db_session.scalar(
            select(func.count())
            .select_from(Membership)
            .join(User, User.id == Membership.user_id)
            .where(Membership.tenant_id == studio.id, User.email == email)
        )
        == 0
    )


# --- a new account ---


async def test_a_new_person_gets_an_account_a_membership_and_a_participant(
    client, two_tenants, db_session, mailer
):
    a = two_tenants.a
    token = await invited_token(client, two_tenants, db_session, mailer, role="coach")

    response = await accept(client, token, name="  Nina New  ")

    assert response.status_code == 200
    tokens = response.json()
    user = await user_named(db_session, "new@example.com")
    assert user.name == "Nina New" and user.locale == "en"
    assert verify_password(GOOD, user.password_hash) and GOOD not in user.password_hash
    membership = await db_session.scalar(select(Membership).where(Membership.user_id == user.id))
    assert (membership.tenant_id, membership.role) == (a.id, "coach")
    participant = await db_session.scalar(select(Participant).where(Participant.user_id == user.id))
    assert participant.tenant_id == a.id and participant.name == "Nina New"
    group = await db_session.scalar(select(Group.id).where(Group.tenant_id == a.id))
    assert participant.group_id == group
    invite_row = await db_session.scalar(select(Invite).where(Invite.tenant_id == a.id))
    assert invite_row.accepted_at is not None
    # The person is signed in: the access token works and the refresh token is a stored login.
    me = await client.get("/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200
    assert [(m["tenant"]["id"], m["role"]) for m in me.json()["memberships"]] == [
        (str(a.id), "coach")
    ]
    assert me.json()["memberships"][0]["participant_id"] == str(participant.id)
    stored = await db_session.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == hash_refresh_token(tokens["refresh_token"])
        )
    )
    assert stored.user_id == user.id


async def test_a_hebrew_studio_makes_a_hebrew_account(client, two_tenants, db_session, mailer):
    await db_session.execute(
        update(Tenant).where(Tenant.id == two_tenants.a.id).values(default_locale="he")
    )
    token = await invited_token(client, two_tenants, db_session, mailer)

    await accept(client, token, name="Nina")

    assert (await user_named(db_session, "new@example.com")).locale == "he"


async def test_a_new_account_needs_a_name(client, two_tenants, db_session, mailer):
    token = await invited_token(client, two_tenants, db_session, mailer)

    response = await accept(client, token)

    assert response.status_code == 422 and response.json() == {"detail": "name_required"}
    assert await user_named(db_session, "new@example.com") is None


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("short", "password_too_short"),
        ("x" * 129, "password_too_long"),
        ("a-fine-long-password", "password_needs_uppercase"),
    ],
)
async def test_a_password_that_breaks_a_rule_creates_nothing_and_can_be_retried(
    client, two_tenants, db_session, mailer, password, code
):
    token = await invited_token(client, two_tenants, db_session, mailer)

    response = await accept(client, token, name="Nina", password=password)

    assert response.status_code == 422 and response.json() == {"detail": code}
    assert await user_named(db_session, "new@example.com") is None
    assert (await accept(client, token, name="Nina")).status_code == 200  # the link still works


# --- an email that already has an account ---


async def existing_account(db_session, email="member@studio-b.example.com", password=GOOD):
    """Gives an existing user a password. Plain values come back, not the ORM object: the endpoint's
    commit expires loaded objects, and reading one afterwards fails in async code."""
    user = await user_named(db_session, email)
    user.password_hash = hash_password(password) if password else None
    await db_session.flush()
    return SimpleNamespace(id=user.id, email=user.email, name=user.name)


async def test_an_existing_account_joins_after_proving_its_password(
    client, two_tenants, db_session, mailer
):
    a = two_tenants.a
    user = await existing_account(db_session)
    users_before = await db_session.scalar(select(func.count()).select_from(User))
    token = await invited_token(
        client, two_tenants, db_session, mailer, email=user.email, role="coach"
    )

    response = await accept(client, token, name="Ignored Name", password=GOOD)

    assert response.status_code == 200
    assert await db_session.scalar(select(func.count()).select_from(User)) == users_before
    membership = await db_session.scalar(
        select(Membership).where(Membership.user_id == user.id, Membership.tenant_id == a.id)
    )
    assert membership.role == "coach"
    participant = await db_session.scalar(
        select(Participant).where(Participant.user_id == user.id, Participant.tenant_id == a.id)
    )
    assert participant.name != "Ignored Name" and participant.name == user.name
    me = await client.get(
        "/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"}
    )
    assert len(me.json()["memberships"]) == 2  # its own studio and the new one


async def test_a_wrong_password_for_an_existing_account_joins_nothing(
    client, two_tenants, db_session, mailer
):
    user = await existing_account(db_session)
    token = await invited_token(client, two_tenants, db_session, mailer, email=user.email)

    response = await accept(client, token, password="not-the-right-password")

    assert response.status_code == 401 and response.json() == {"detail": "invalid_credentials"}
    assert (
        await db_session.scalar(
            select(func.count())
            .select_from(Membership)
            .where(Membership.user_id == user.id, Membership.tenant_id == two_tenants.a.id)
        )
        == 0
    )
    assert (await accept(client, token)).status_code == 200  # the right password still works


async def test_an_account_without_a_password_cannot_be_joined_this_way(
    client, two_tenants, db_session, mailer
):
    user = await existing_account(db_session, password=None)
    token = await invited_token(client, two_tenants, db_session, mailer, email=user.email)

    response = await accept(client, token)

    assert response.status_code == 401


async def test_someone_who_joined_in_the_meantime_gets_already_member(
    client, two_tenants, db_session, mailer
):
    user = await existing_account(db_session)
    token = await invited_token(client, two_tenants, db_session, mailer, email=user.email)
    db_session.add(Membership(tenant_id=two_tenants.a.id, user_id=user.id, role="member"))
    await db_session.flush()

    response = await accept(client, token)

    assert response.status_code == 409 and response.json() == {"detail": "already_member"}


# --- links that do not work: all the same answer ---


async def test_a_used_link_is_not_found(client, two_tenants, db_session, mailer):
    token = await invited_token(client, two_tenants, db_session, mailer)
    assert (await accept(client, token, name="Nina")).status_code == 200

    response = await accept(client, token, name="Nina")

    assert response.status_code == 404 and response.json() == {"detail": "invite_not_found"}
    assert await db_session.scalar(select(func.count()).select_from(Participant)) == 7  # 6 + Nina


async def test_an_expired_link_is_not_found(client, two_tenants, db_session, mailer):
    token = await invited_token(client, two_tenants, db_session, mailer)
    await db_session.execute(
        update(Invite).values(expires_at=datetime.now(UTC) - timedelta(days=1))
    )

    response = await accept(client, token, name="Nina")

    assert response.status_code == 404 and response.json() == {"detail": "invite_not_found"}
    assert await user_named(db_session, "new@example.com") is None


async def test_an_unknown_link_is_not_found(client):
    response = await accept(client, "not-a-real-token", name="Nina")

    assert response.status_code == 404 and response.json() == {"detail": "invite_not_found"}


async def test_a_replaced_link_stops_working(client, two_tenants, db_session, mailer):
    old = await invited_token(client, two_tenants, db_session, mailer)
    new = await invited_token(client, two_tenants, db_session, mailer)

    assert (await accept(client, old, name="Nina")).status_code == 404
    assert (await accept(client, new, name="Nina")).status_code == 200


# --- requests at the same moment, with real commits ---


async def committed_invite(engine, email, tenant_slug="pilot-studio", role="member") -> str:
    """A pending invite in a committed studio (made, with a group, if it does not exist yet).
    Returns its token."""
    token = f"token-{uuid.uuid4().hex}"
    async with AsyncSession(engine) as db:
        tenant = await db.scalar(select(Tenant).where(Tenant.slug == tenant_slug))
        if tenant is None:
            tenant = Tenant(name=tenant_slug, slug=tenant_slug, timezone="UTC")
            db.add(tenant)
            await db.flush()
            db.add(Group(tenant_id=tenant.id, name="Adults"))
            await db.flush()
        group = await db.scalar(select(Group.id).where(Group.tenant_id == tenant.id))
        owner = await db.scalar(select(User.id).where(User.email == "owner@example.com"))
        db.add(
            Invite(
                tenant_id=tenant.id,
                email=email,
                role=role,
                group_id=group,
                token_hash=hash_refresh_token(token),
                expires_at=datetime.now(UTC) + timedelta(days=7),
                invited_by=owner,
            )
        )
        await db.commit()
    return token


async def test_two_accepts_of_one_link_at_once_let_exactly_one_through(
    committed_engine, real_client
):
    token = await committed_invite(committed_engine, "twin@example.com")

    first, second = await asyncio.gather(
        accept(real_client, token, name="Twin"), accept(real_client, token, name="Twin")
    )

    assert sorted([first.status_code, second.status_code]) == [200, 404]
    async with AsyncSession(committed_engine) as db:
        user_id = await db.scalar(select(User.id).where(User.email == "twin@example.com"))
        for table in (Membership, Participant):
            count = await db.scalar(
                select(func.count()).select_from(table).where(table.user_id == user_id)
            )
            assert count == 1


async def test_two_invites_for_one_new_email_at_once_make_one_account(
    committed_engine, real_client
):
    one = await committed_invite(committed_engine, "both@example.com", "pilot-studio")
    two = await committed_invite(committed_engine, "both@example.com", "second-studio")

    first, second = await asyncio.gather(
        accept(real_client, one, name="Both"), accept(real_client, two, name="Both")
    )

    # Whichever creates the account first wins. The other either finds it and joins with the same
    # password (200), or collides on the unique email (409); never an error page.
    assert {first.status_code, second.status_code} <= {200, 409}
    assert 200 in {first.status_code, second.status_code}
    async with AsyncSession(committed_engine) as db:
        assert (
            await db.scalar(
                select(func.count()).select_from(User).where(User.email == "both@example.com")
            )
            == 1
        )


# --- the legal documents (step 55) ---


async def test_joining_records_which_legal_version_was_accepted_and_when(
    client, two_tenants, db_session, mailer
):
    token = await invited_token(client, two_tenants, db_session, mailer)

    assert (await accept(client, token, name="Nina New")).status_code == 200

    user = await user_named(db_session, "new@example.com")
    membership = await db_session.scalar(select(Membership).where(Membership.user_id == user.id))
    assert membership.consent_version == get_settings().legal_version
    assert abs(datetime.now(UTC) - membership.consented_at) < timedelta(minutes=1)


@pytest.mark.parametrize("version", ["old-version", ""])
async def test_another_legal_version_is_refused_and_the_link_still_works(
    client, two_tenants, db_session, mailer, version
):
    token = await invited_token(client, two_tenants, db_session, mailer)

    refused = await accept(client, token, name="Nina New", legal_version=version)

    assert refused.status_code == 422 and refused.json()["detail"] == "legal_version_mismatch"
    await nothing_joined(db_session, two_tenants.a, "new@example.com")
    invite_row = await db_session.scalar(select(Invite).where(Invite.tenant_id == two_tenants.a.id))
    assert invite_row.accepted_at is None
    assert (await accept(client, token, name="Nina New")).status_code == 200  # the same link


async def test_the_legal_version_is_required(client, two_tenants, db_session, mailer):
    token = await invited_token(client, two_tenants, db_session, mailer)

    response = await client.post(
        "/invites/accept", json={"token": token, "password": GOOD, "name": "Nina New"}
    )

    assert response.status_code == 422
    await nothing_joined(db_session, two_tenants.a, "new@example.com")
