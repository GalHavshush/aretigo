import asyncio
import secrets
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import lock_user
from app.models import PasswordReset, RefreshToken, User
from app.security import hash_password, hash_refresh_token
from app.seed import PILOT_PASSWORD
from tests.test_invite_accept import GOOD, existing_account
from tests.test_password_reset_request import ask, token_in

NEW = "A-brand-new-password-2"
CONFIRM = "/auth/password-reset/confirm"


async def confirm(client, token, password=NEW):
    return await client.post(CONFIRM, json={"token": token, "password": password})


async def login(client, email, password):
    return await client.post("/auth/login", json={"email": email, "password": password})


async def reset_link(client, db_session, mailer):
    """An account with a password that asked for a reset: (account, token from the email)."""
    user = await existing_account(db_session)
    await ask(client, user.email)
    return user, token_in(mailer.sent[-1])


async def test_the_link_sets_the_new_password_and_is_used_up(
    client, two_tenants, db_session, mailer
):
    user, token = await reset_link(client, db_session, mailer)

    response = await confirm(client, token)

    assert response.status_code == 204 and response.content == b""
    assert (await login(client, user.email, NEW)).status_code == 200
    assert (await login(client, user.email, GOOD)).status_code == 401
    row = await db_session.scalar(select(PasswordReset))
    assert row.used_at is not None
    stored = await db_session.scalar(select(User.password_hash).where(User.id == user.id))
    assert NEW not in stored  # a hash, never the password


async def test_choosing_a_new_password_ends_every_login(client, two_tenants, db_session, mailer):
    user, token = await reset_link(client, db_session, mailer)
    phone = (await login(client, user.email, GOOD)).json()["refresh_token"]
    tablet = (await login(client, user.email, GOOD)).json()["refresh_token"]

    await confirm(client, token)

    for refresh_token in (phone, tablet):
        again = await client.post("/auth/refresh", json={"refresh_token": refresh_token})
        assert again.status_code == 401
    live = await db_session.scalars(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None)
        )
    )
    assert list(live) == []


async def test_the_person_is_not_logged_in_by_the_link(client, two_tenants, db_session, mailer):
    _, token = await reset_link(client, db_session, mailer)

    assert (await confirm(client, token)).content == b""  # no tokens in the answer


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("short", "password_too_short"),
        ("x" * 129, "password_too_long"),
        ("a-fine-long-password", "password_needs_uppercase"),
    ],
)
async def test_a_password_that_breaks_a_rule_changes_nothing_and_can_be_retried(
    client, two_tenants, db_session, mailer, password, code
):
    user, token = await reset_link(client, db_session, mailer)
    session_token = (await login(client, user.email, GOOD)).json()["refresh_token"]

    response = await confirm(client, token, password)

    assert response.status_code == 422 and response.json() == {"detail": code}
    assert (await login(client, user.email, GOOD)).status_code == 200  # old password still works
    refreshed = await client.post("/auth/refresh", json={"refresh_token": session_token})
    assert refreshed.status_code == 200  # nobody was signed out
    assert (await confirm(client, token)).status_code == 204  # the link still works


@pytest.mark.parametrize(
    "why", ["unknown", "expired", "used", "replaced", "deleted", "no_password"]
)
async def test_a_link_that_does_not_work_is_not_found(client, two_tenants, db_session, mailer, why):
    user, token = await reset_link(client, db_session, mailer)
    if why == "unknown":
        token = "not-a-real-token"
    elif why == "expired":
        await db_session.execute(
            update(PasswordReset).values(expires_at=datetime.now(UTC) - timedelta(minutes=1))
        )
    elif why == "used":
        assert (await confirm(client, token)).status_code == 204
    elif why == "replaced":
        await ask(client, user.email)  # a newer link kills the first
    elif why == "deleted":
        await db_session.execute(
            update(User).where(User.id == user.id).values(deleted_at=datetime.now(UTC))
        )
    else:
        await db_session.execute(update(User).where(User.id == user.id).values(password_hash=None))

    response = await confirm(client, token, "Another-good-pass-3")

    assert response.status_code == 404 and response.json() == {"detail": "reset_not_found"}
    if why not in ("used", "deleted", "no_password"):
        assert (await login(client, user.email, GOOD)).status_code == 200  # nothing changed


async def committed_reset(engine, email="owner@example.com") -> str:
    """A pending reset in the committed database; returns its token."""
    token = secrets.token_urlsafe(32)
    async with AsyncSession(engine) as db:
        user_id = await db.scalar(select(User.id).where(User.email == email))
        db.add(
            PasswordReset(
                user_id=user_id,
                token_hash=hash_refresh_token(token),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        await db.commit()
    return token


async def test_two_requests_with_one_link_let_exactly_one_through(committed_engine, real_client):
    token = await committed_reset(committed_engine)

    first, second = await asyncio.gather(
        confirm(real_client, token, "First-good-password-1"),
        confirm(real_client, token, "Second-good-password-2"),
    )

    assert sorted([first.status_code, second.status_code]) == [204, 404]
    winner = "First-good-password-1" if first.status_code == 204 else "Second-good-password-2"
    assert (await login(real_client, "owner@example.com", winner)).status_code == 200


async def test_a_login_that_checked_the_old_password_is_refused_after_the_reset(
    committed_engine, real_client, wait_for_lock_wait
):
    # A reset "in flight": it holds the user lock and has written the new hash, uncommitted.
    async with AsyncSession(committed_engine) as resetting:
        user_id = await resetting.scalar(select(User.id).where(User.email == "owner@example.com"))
        await lock_user(resetting, user_id)
        await resetting.execute(
            update(User).where(User.id == user_id).values(password_hash=hash_password(NEW))
        )

        # This login still sees (and passes) the old password, then must wait for the reset.
        attempt = asyncio.create_task(login(real_client, "owner@example.com", PILOT_PASSWORD))
        await wait_for_lock_wait(committed_engine, request=attempt)
        assert not attempt.done()

        await resetting.commit()
        response = await asyncio.wait_for(attempt, timeout=5)

    assert response.status_code == 401 and response.json() == {"detail": "invalid_credentials"}
    assert (await login(real_client, "owner@example.com", NEW)).status_code == 200
