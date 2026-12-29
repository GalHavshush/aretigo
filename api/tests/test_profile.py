"""Changing your own name and password (step 58a), and language (step 83)."""

import asyncio

import pytest
from sqlalchemy import select

from app.models import Participant, User
from app.security import create_access_token
from tests.test_invite_accept import GOOD, existing_account
from tests.test_password_reset_confirm import login

NEW = "A-brand-new-password-2"


def bearer(user_id) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(user_id)}"}


@pytest.fixture
async def user(db_session, two_tenants):
    return await existing_account(db_session)


async def change(client, user, current=GOOD, new=NEW):
    return await client.put(
        "/me/password",
        json={"current_password": current, "new_password": new},
        headers=bearer(user.id),
    )


# --- name ---


async def test_the_name_changes_and_is_trimmed(client, db_session, user):
    response = await client.patch("/me", json={"name": "  Dana Levi "}, headers=bearer(user.id))

    assert response.status_code == 200
    assert response.json()["name"] == "Dana Levi"
    assert await db_session.scalar(select(User.name).where(User.id == user.id)) == "Dana Levi"


async def test_a_studios_record_of_the_person_keeps_its_name(client, db_session, user):
    before = await db_session.scalar(select(Participant.name).where(Participant.user_id == user.id))

    await client.patch("/me", json={"name": "Someone Else"}, headers=bearer(user.id))

    after = await db_session.scalar(select(Participant.name).where(Participant.user_id == user.id))
    assert after == before != "Someone Else"


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "a\x00b"])
async def test_a_bad_name_is_refused(client, user, name):
    response = await client.patch("/me", json={"name": name}, headers=bearer(user.id))

    assert response.status_code == 422


async def test_changing_the_name_needs_a_login(client):
    assert (await client.patch("/me", json={"name": "X"})).status_code == 401


# --- language ---


async def saved(db_session, user_id) -> tuple[str, str]:
    row = await db_session.execute(select(User.name, User.locale).where(User.id == user_id))
    return tuple(row.one())


async def test_the_language_changes_for_this_person_only(client, db_session, two_tenants, user):
    others = select(User.locale).where(User.id != user.id)
    name = user.name

    response = await client.patch("/me", json={"locale": "he"}, headers=bearer(user.id))

    assert (response.status_code, response.json()["locale"]) == (200, "he")
    assert await saved(db_session, user.id) == (name, "he")
    assert set(await db_session.scalars(others)) == {"en"}


async def test_a_change_of_name_keeps_the_language_and_both_can_change_at_once(
    client, db_session, user
):
    await client.patch("/me", json={"name": "Dana", "locale": "he"}, headers=bearer(user.id))
    assert await saved(db_session, user.id) == ("Dana", "he")

    await client.patch("/me", json={"name": "Noa"}, headers=bearer(user.id))
    assert await saved(db_session, user.id) == ("Noa", "he")


@pytest.mark.parametrize("bad", [{"locale": x} for x in ("fr", "HE", "", None)] + [{"name": None}])
async def test_an_unsupported_language_or_a_null_changes_nothing(client, db_session, user, bad):
    before = await saved(db_session, user.id)

    # The good field beside the bad one must not be saved either.
    response = await client.patch(
        "/me", json={"name": "Dana", "locale": "he"} | bad, headers=bearer(user.id)
    )

    assert response.status_code == 422
    assert await saved(db_session, user.id) == before


async def test_an_empty_change_is_fine_and_changes_nothing(client, db_session, user):
    before = await saved(db_session, user.id)

    response = await client.patch("/me", json={}, headers=bearer(user.id))

    assert response.status_code == 200
    assert await saved(db_session, user.id) == before


async def test_the_next_email_is_in_the_new_language(client, user, mailer):
    await client.patch("/me", json={"locale": "he"}, headers=bearer(user.id))

    await client.post("/auth/password-reset/request", json={"email": user.email})

    assert "איפוס" in mailer.sent[0].subject


# --- password ---


async def test_the_new_password_works_and_the_old_one_does_not(client, user):
    response = await change(client, user)

    assert response.status_code == 200
    assert (await login(client, user.email, NEW)).status_code == 200
    assert (await login(client, user.email, GOOD)).status_code == 401


async def test_this_device_stays_signed_in_and_the_others_do_not(client, user):
    other = (await login(client, user.email, GOOD)).json()["refresh_token"]

    response = await change(client, user)

    tokens = response.json()
    mine = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert mine.status_code == 200
    theirs = await client.post("/auth/refresh", json={"refresh_token": other})
    assert theirs.status_code == 401
    me = await client.get("/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.status_code == 200


async def test_a_wrong_current_password_changes_nothing(client, user):
    response = await change(client, user, current="Not-the-password-9!")

    assert (response.status_code, response.json()) == (403, {"detail": "invalid_password"})
    assert (await login(client, user.email, GOOD)).status_code == 200


@pytest.mark.parametrize(
    ("new", "code"),
    [
        ("Short-1!", "password_too_short"),
        ("no-capitals-here-1!", "password_needs_uppercase"),
        ("NO-LOWERCASE-HERE-1!", "password_needs_lowercase"),
        ("No-digits-in-here-!", "password_needs_digit"),
        ("NoSymbolsInHere123", "password_needs_symbol"),
        (GOOD, "password_unchanged"),
    ],
)
async def test_a_new_password_that_breaks_a_rule_is_refused(client, user, new, code):
    response = await change(client, user, new=new)

    assert (response.status_code, response.json()) == (422, {"detail": code})
    assert (await login(client, user.email, GOOD)).status_code == 200


async def test_an_account_without_a_password_cannot_confirm(client, db_session, two_tenants):
    nobody = await existing_account(db_session, email="owner@studio-a.example.com", password=None)

    response = await change(client, nobody)

    assert (response.status_code, response.json()) == (
        409,
        {"detail": "reauthentication_unavailable"},
    )


async def test_changing_the_password_needs_a_login(client):
    response = await client.put(
        "/me/password", json={"current_password": GOOD, "new_password": NEW}
    )

    assert response.status_code == 401


async def test_two_changes_at_once_take_turns(committed_engine, real_client):
    from app.seed import PILOT_PASSWORD

    tokens = (await login(real_client, "owner@example.com", PILOT_PASSWORD)).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}

    async def go(new):
        return await real_client.put(
            "/me/password",
            json={"current_password": PILOT_PASSWORD, "new_password": new},
            headers=headers,
        )

    first, second = await asyncio.gather(go("First-good-password-1"), go("Second-good-password-2"))

    # One wins; the other checked a password that is no longer the current one.
    assert sorted([first.status_code, second.status_code]) == [200, 403]
    winner = "First-good-password-1" if first.status_code == 200 else "Second-good-password-2"
    assert (await login(real_client, "owner@example.com", winner)).status_code == 200
