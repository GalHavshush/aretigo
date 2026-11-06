import re
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.models import PasswordReset, User
from app.security import hash_refresh_token
from tests.test_invite_accept import existing_account

URL = "/auth/password-reset/request"


async def ask(client, email):
    return await client.post(URL, json={"email": email})


def token_in(email) -> str:
    return re.search(r"token=([\w-]+)", email.body).group(1)


async def resets(db_session) -> list[PasswordReset]:
    return list(await db_session.scalars(select(PasswordReset)))


async def test_a_known_email_gets_a_one_time_link(client, two_tenants, db_session, mailer):
    user = await existing_account(db_session)

    response = await ask(client, user.email)

    assert response.status_code == 202 and response.content == b""
    (email,) = mailer.sent
    assert email.to == user.email and user.name in email.body
    assert email.body.count("aretigo://reset-password?token=") == 1
    (row,) = await resets(db_session)
    assert row.user_id == user.id and row.used_at is None
    # Only the hash is stored: the token itself is nowhere in the row.
    token = token_in(email)
    assert row.token_hash == hash_refresh_token(token)
    assert token not in str(row.__dict__)
    assert abs(row.expires_at - (datetime.now(UTC) + timedelta(hours=1))) < timedelta(minutes=1)


async def test_the_email_is_matched_the_way_login_matches_it(
    client, two_tenants, db_session, mailer
):
    user = await existing_account(db_session)

    response = await ask(client, f"  {user.email.upper()} ")

    assert response.status_code == 202 and len(mailer.sent) == 1


async def test_the_email_is_in_the_persons_language(client, two_tenants, db_session, mailer):
    user = await existing_account(db_session)
    await db_session.execute(update(User).where(User.id == user.id).values(locale="he"))

    await ask(client, user.email)

    assert "איפוס" in mailer.sent[0].subject


@pytest.mark.parametrize("why", ["unknown", "no_password", "deleted"])
async def test_an_email_that_cannot_reset_gets_the_same_answer_and_nothing_is_sent(
    client, two_tenants, db_session, mailer, why
):
    user = await existing_account(db_session)
    email = user.email
    if why == "unknown":
        email = "nobody@example.com"
    elif why == "no_password":
        await db_session.execute(update(User).where(User.id == user.id).values(password_hash=None))
    else:
        await db_session.execute(
            update(User).where(User.id == user.id).values(deleted_at=datetime.now(UTC))
        )
    known = await ask(
        client, (await existing_account(db_session, "owner@studio-a.example.com")).email
    )
    mailer.sent.clear()

    response = await ask(client, email)

    assert (response.status_code, response.content) == (known.status_code, known.content)
    assert mailer.sent == []
    assert await db_session.scalar(select(func.count()).select_from(PasswordReset)) == 1  # known's


async def test_asking_again_replaces_the_earlier_link(client, two_tenants, db_session, mailer):
    user = await existing_account(db_session)

    await ask(client, user.email)
    await ask(client, user.email)

    (row,) = await resets(db_session)  # one pending reset, not two
    first, second = (token_in(e) for e in mailer.sent)
    assert first != second and row.token_hash == hash_refresh_token(second)


async def test_a_mail_failure_keeps_no_link_and_still_answers_202(
    client, two_tenants, db_session, mailer
):
    user = await existing_account(db_session)
    mailer.fail = True

    response = await ask(client, user.email)

    assert response.status_code == 202
    assert await resets(db_session) == []


async def test_a_malformed_email_is_rejected_by_validation(client):
    assert (await ask(client, "not-an-email")).status_code == 422
