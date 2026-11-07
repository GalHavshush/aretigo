"""Changing your own email, confirmed from the new address (step 58b)."""

import asyncio
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import EmailChange, User
from app.security import hash_refresh_token
from app.seed import PILOT_PASSWORD
from tests.test_invite_accept import GOOD, existing_account
from tests.test_password_reset_confirm import login
from tests.test_password_reset_request import token_in
from tests.test_profile import bearer

NEW = "new.address@example.com"
CONFIRM = "/me/email/confirm"


async def ask(client, user, new=NEW, password=GOOD):
    return await client.post(
        "/me/email", json={"current_password": password, "new_email": new}, headers=bearer(user.id)
    )


async def confirm(client, token):
    return await client.post(CONFIRM, json={"token": token})


async def stored_email(db_session, user) -> str:
    return await db_session.scalar(select(User.email).where(User.id == user.id))


async def requested(client, db_session, mailer):
    """An account that asked to move to NEW: (account, token from the mail)."""
    user = await existing_account(db_session)
    assert (await ask(client, user)).status_code == 202
    return user, token_in(mailer.sent[-1])


# --- asking ---


async def test_the_link_goes_to_the_new_address_and_nothing_changes_yet(
    client, two_tenants, db_session, mailer
):
    user = await existing_account(db_session)

    response = await ask(client, user, new="  New.Address@Example.com ")

    assert response.status_code == 202 and response.content == b""
    (email,) = mailer.sent
    assert email.to == NEW and user.name in email.body
    assert email.body.count("aretigo://confirm-email?token=") == 1
    assert await stored_email(db_session, user) == user.email
    row = await db_session.scalar(select(EmailChange))
    assert (row.user_id, row.new_email, row.used_at) == (user.id, NEW, None)
    token = token_in(email)
    assert row.token_hash == hash_refresh_token(token) and token not in str(row.__dict__)
    assert abs(row.expires_at - (datetime.now(UTC) + timedelta(hours=1))) < timedelta(minutes=1)


async def test_the_mail_is_in_the_persons_language(client, two_tenants, db_session, mailer):
    user = await existing_account(db_session)
    await db_session.execute(update(User).where(User.id == user.id).values(locale="he"))

    await ask(client, user)

    assert "אישור" in mailer.sent[0].subject


async def test_a_wrong_password_sends_nothing(client, two_tenants, db_session, mailer):
    user = await existing_account(db_session)

    response = await ask(client, user, password="Not-the-password-9!")

    assert (response.status_code, response.json()) == (403, {"detail": "invalid_password"})
    assert mailer.sent == []


async def test_the_same_address_is_refused(client, two_tenants, db_session, mailer):
    user = await existing_account(db_session)

    response = await ask(client, user, new=user.email.upper())

    assert (response.status_code, response.json()) == (422, {"detail": "email_unchanged"})


async def test_an_address_that_has_an_account_is_refused(client, two_tenants, db_session, mailer):
    user = await existing_account(db_session)

    response = await ask(client, user, new="owner@studio-a.example.com")

    assert (response.status_code, response.json()) == (409, {"detail": "email_taken"})
    assert mailer.sent == []


async def test_a_bad_address_is_refused(client, two_tenants, db_session):
    user = await existing_account(db_session)

    assert (await ask(client, user, new="not-an-email")).status_code == 422


async def test_an_account_without_a_password_cannot_ask(client, two_tenants, db_session):
    nobody = await existing_account(db_session, email="owner@studio-a.example.com", password=None)

    response = await ask(client, nobody)

    assert (response.status_code, response.json()) == (
        409,
        {"detail": "reauthentication_unavailable"},
    )


async def test_asking_needs_a_login(client):
    response = await client.post("/me/email", json={"current_password": GOOD, "new_email": NEW})

    assert response.status_code == 401


async def test_asking_again_replaces_the_link(client, two_tenants, db_session, mailer):
    user, first = await requested(client, db_session, mailer)

    await ask(client, user, new="second@example.com")

    assert await db_session.scalar(select(func.count()).select_from(EmailChange)) == 1
    assert (await confirm(client, first)).status_code == 404
    assert (await confirm(client, token_in(mailer.sent[-1]))).status_code == 204
    assert await stored_email(db_session, user) == "second@example.com"


async def test_a_failed_send_leaves_no_link(client, two_tenants, db_session, mailer):
    user = await existing_account(db_session)
    mailer.fail = True

    response = await ask(client, user)

    assert (response.status_code, response.json()) == (502, {"detail": "email_failed"})
    assert await db_session.scalar(select(func.count()).select_from(EmailChange)) == 0


# --- confirming ---


async def test_the_link_changes_the_email_and_is_used_up(client, two_tenants, db_session, mailer):
    user, token = await requested(client, db_session, mailer)

    response = await confirm(client, token)

    assert response.status_code == 204 and response.content == b""
    assert (await login(client, NEW, GOOD)).status_code == 200
    assert (await login(client, user.email, GOOD)).status_code == 401
    assert (await confirm(client, token)).status_code == 404


async def test_confirming_ends_every_login(client, two_tenants, db_session, mailer):
    user, token = await requested(client, db_session, mailer)
    phone = (await login(client, user.email, GOOD)).json()["refresh_token"]

    await confirm(client, token)

    again = await client.post("/auth/refresh", json={"refresh_token": phone})
    assert again.status_code == 401


async def test_an_unknown_or_expired_link_is_refused(client, two_tenants, db_session, mailer):
    _, token = await requested(client, db_session, mailer)
    assert (await confirm(client, secrets.token_urlsafe(32))).status_code == 404
    await db_session.execute(
        update(EmailChange).values(expires_at=datetime.now(UTC) - timedelta(seconds=1))
    )

    response = await confirm(client, token)

    assert (response.status_code, response.json()) == (404, {"detail": "email_change_not_found"})


async def test_an_address_taken_meanwhile_refuses_and_keeps_the_link_unused(
    client, two_tenants, db_session, mailer
):
    user, token = await requested(client, db_session, mailer)
    await db_session.execute(
        update(User).where(User.email == "owner@studio-a.example.com").values(email=NEW)
    )
    await db_session.flush()

    response = await confirm(client, token)

    assert (response.status_code, response.json()) == (409, {"detail": "email_taken"})
    assert await stored_email(db_session, user) == user.email


async def test_a_deleted_account_cannot_confirm(client, two_tenants, db_session, mailer):
    user, token = await requested(client, db_session, mailer)
    await db_session.execute(
        update(User).where(User.id == user.id).values(deleted_at=datetime.now(UTC))
    )

    assert (await confirm(client, token)).status_code == 404


async def test_two_requests_with_one_link_let_exactly_one_through(committed_engine, real_client):
    token = secrets.token_urlsafe(32)
    async with AsyncSession(committed_engine) as db:
        user_id = await db.scalar(select(User.id).where(User.email == "owner@example.com"))
        db.add(
            EmailChange(
                user_id=user_id,
                new_email=NEW,
                token_hash=hash_refresh_token(token),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
        await db.commit()

    first, second = await asyncio.gather(confirm(real_client, token), confirm(real_client, token))

    assert sorted([first.status_code, second.status_code]) == [204, 404]
    assert (await login(real_client, NEW, PILOT_PASSWORD)).status_code == 200
