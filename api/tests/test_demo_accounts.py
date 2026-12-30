"""The shared logins of the public demo (step 87b): nobody can lock the next visitor out of them."""

import pytest
from sqlalchemy import select

from app.config import Settings, get_settings
from app.models import Membership, User
from app.security import hash_password

PASSWORD = "Shared-demo-pass-1"
NEW = "A-brand-new-password-2"

# What a visitor can try on a demo account, by the role that does it and the role it is done to.
ATTEMPTS = {
    "change the password": (
        "PUT", "/me/password", "member", "member",
        {"current_password": PASSWORD, "new_password": NEW}, 200,
    ),
    "change the email": (
        "POST", "/me/email", "member", "member",
        {"current_password": PASSWORD, "new_email": "mine@example.com"}, 202,
    ),
    "delete the account": ("DELETE", "/me", "member", "member", {"password": PASSWORD}, 204),
    "leave the studio": ("DELETE", "/members/me", "member", "member", None, 204),
    "change the role": ("PUT", "/members/{id}/role", "owner", "member", {"role": "coach"}, 200),
    "remove from the studio": ("DELETE", "/members/{id}", "owner", "member", None, 204),
}  # fmt: skip


async def attempt(client, two_tenants, name):
    method, path, actor, target, body, _ = ATTEMPTS[name]
    studio = two_tenants.a
    return await client.request(
        method,
        path.format(id=studio.users[target]),
        json=body,
        headers=two_tenants.headers(studio.users[actor], studio.id),
    )


@pytest.fixture
async def member(db_session, two_tenants) -> User:
    user = await db_session.get_one(User, two_tenants.a.users["member"])
    user.password_hash = hash_password(PASSWORD)
    await db_session.flush()
    return user


async def state(db_session, user_id):
    """Everything an attempt could have changed: the login itself and the place in the studio."""
    return (
        await db_session.execute(
            select(User.email, User.password_hash, User.deleted_at, Membership.role)
            .outerjoin(Membership, Membership.user_id == User.id)
            .where(User.id == user_id)
        )
    ).one()


@pytest.mark.parametrize("name", ATTEMPTS)
async def test_a_demo_account_is_refused_and_stays_as_it_was(
    client, db_session, two_tenants, mailer, monkeypatch, member, name
):
    monkeypatch.setattr(get_settings(), "demo_accounts", [member.email])
    member_id, before = member.id, await state(db_session, member.id)

    response = await attempt(client, two_tenants, name)

    assert (response.status_code, response.json()) == (403, {"detail": "demo_account"})
    assert await state(db_session, member_id) == before
    assert mailer.sent == []


@pytest.mark.parametrize("name", ATTEMPTS)
async def test_any_other_account_can_still_do_it(
    client, two_tenants, mailer, monkeypatch, member, name
):
    monkeypatch.setattr(get_settings(), "demo_accounts", ["someone-else@example.com"])

    response = await attempt(client, two_tenants, name)

    assert response.status_code == ATTEMPTS[name][-1]


async def test_an_owner_of_another_studio_cannot_tell_who_is_a_demo_account(
    client, two_tenants, monkeypatch, member
):
    monkeypatch.setattr(get_settings(), "demo_accounts", [member.email])
    b = two_tenants.b

    response = await client.delete(
        f"/members/{member.id}", headers=two_tenants.headers(b.users["owner"], b.id)
    )

    assert (response.status_code, response.json()) == (404, {"detail": "member_not_found"})


def test_the_list_is_read_from_the_environment_and_is_empty_by_default(monkeypatch):
    monkeypatch.delenv("DEMO_ACCOUNTS", raising=False)
    assert (
        Settings(_env_file=None, database_url="x", jwt_secret="x", cron_secret="x").demo_accounts
        == []
    )

    monkeypatch.setenv("DEMO_ACCOUNTS", '["larkspur-owner", "priya@larkspur.example"]')
    settings = Settings(_env_file=None, database_url="x", jwt_secret="x", cron_secret="x")
    assert settings.demo_accounts == ["larkspur-owner", "priya@larkspur.example"]
