from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update

from app.models import Invite, Membership, User
from tests.test_invite_accept import GOOD, accept, existing_account, invited_token


async def preview(client, token):
    return await client.post("/invites/preview", json={"token": token})


async def test_the_preview_says_what_the_invite_is_for(client, two_tenants, db_session, mailer):
    token = await invited_token(client, two_tenants, db_session, mailer, role="coach")

    response = await preview(client, token)

    assert response.status_code == 200
    assert response.json() == {
        "email": "new@example.com",
        "studio_name": "studio-a",
        "role": "coach",
        "has_account": False,
    }


async def test_the_preview_knows_when_the_email_already_has_an_account(
    client, two_tenants, db_session, mailer
):
    user = await existing_account(db_session)
    token = await invited_token(client, two_tenants, db_session, mailer, email=user.email)

    response = await preview(client, token)

    assert response.json()["has_account"] is True
    assert response.json()["email"] == user.email


async def test_the_preview_never_returns_the_token_or_its_hash(
    client, two_tenants, db_session, mailer
):
    token = await invited_token(client, two_tenants, db_session, mailer)
    invite_row = await db_session.scalar(select(Invite))

    body = (await preview(client, token)).text

    assert token not in body and invite_row.token_hash not in body


async def test_previewing_changes_nothing_and_can_be_repeated(
    client, two_tenants, db_session, mailer
):
    token = await invited_token(client, two_tenants, db_session, mailer)
    users = await db_session.scalar(select(func.count()).select_from(User))
    memberships = await db_session.scalar(select(func.count()).select_from(Membership))

    first = await preview(client, token)
    second = await preview(client, token)

    assert first.status_code == second.status_code == 200
    assert await db_session.scalar(select(func.count()).select_from(User)) == users
    assert await db_session.scalar(select(func.count()).select_from(Membership)) == memberships
    invite_row = await db_session.scalar(select(Invite))
    assert invite_row.accepted_at is None
    assert (await accept(client, token, name="Nina", password=GOOD)).status_code == 200


@pytest.mark.parametrize("why", ["unknown", "expired", "used", "replaced"])
async def test_a_link_that_does_not_work_is_not_found(client, two_tenants, db_session, mailer, why):
    token = await invited_token(client, two_tenants, db_session, mailer)
    if why == "unknown":
        token = "not-a-real-token"
    elif why == "expired":
        await db_session.execute(
            update(Invite).values(expires_at=datetime.now(UTC) - timedelta(days=1))
        )
    elif why == "used":
        assert (await accept(client, token, name="Nina")).status_code == 200
    else:
        await invited_token(client, two_tenants, db_session, mailer)  # a resend kills the first

    response = await preview(client, token)

    assert response.status_code == 404 and response.json() == {"detail": "invite_not_found"}
