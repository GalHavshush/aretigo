from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import LoginAttempt
from app.seed import PILOT_PASSWORD, seed

LIMIT = get_settings().login_max_failures


@pytest.fixture(autouse=True)
async def seeded(db_session):
    await seed(db_session)


async def login(client, email, password, ip=None):
    headers = {"X-Test-IP": ip} if ip else {}
    return await client.post(
        "/auth/login", json={"email": email, "password": password}, headers=headers
    )


async def fail(client, email="owner@example.com", times=LIMIT):
    for _ in range(times):
        assert (await login(client, email, "wrong-password")).status_code == 401


async def test_the_right_password_is_refused_once_the_pair_is_locked(client):
    await fail(client)

    response = await login(client, "owner@example.com", PILOT_PASSWORD)

    assert response.status_code == 401
    assert response.json() == {"detail": "invalid_credentials"}  # looks like any wrong password


async def test_one_failure_short_of_the_limit_still_lets_the_right_password_in(client):
    await fail(client, times=LIMIT - 1)

    assert (await login(client, "owner@example.com", PILOT_PASSWORD)).status_code == 200


async def test_another_email_from_the_same_ip_is_not_locked(client):
    await fail(client)

    assert (await login(client, "coach@example.com", PILOT_PASSWORD)).status_code == 200


async def test_the_same_email_from_another_ip_is_not_locked(client, monkeypatch):
    await fail(client)
    monkeypatch.setenv("CLIENT_IP_HEADER", "X-Test-IP")
    get_settings.cache_clear()

    response = await login(client, "owner@example.com", PILOT_PASSWORD, ip="203.0.113.7")

    assert response.status_code == 200
    get_settings.cache_clear()


async def test_the_lock_ends_when_the_failures_age_out_of_the_window(client, db_session):
    await fail(client)
    old = datetime.now(UTC) - timedelta(minutes=get_settings().login_lockout_minutes + 1)
    for attempt in (await db_session.scalars(select(LoginAttempt))).all():
        attempt.created_at = old
    await db_session.flush()

    assert (await login(client, "owner@example.com", PILOT_PASSWORD)).status_code == 200


async def test_a_success_clears_the_failures(client, db_session):
    await fail(client, times=LIMIT - 1)
    await login(client, "owner@example.com", PILOT_PASSWORD)

    assert await db_session.scalar(select(func.count()).select_from(LoginAttempt)) == 0


async def test_attempts_while_locked_are_not_recorded(client, db_session):
    await fail(client)
    await login(client, "owner@example.com", "wrong-password")

    assert await db_session.scalar(select(func.count()).select_from(LoginAttempt)) == LIMIT


async def test_emails_are_counted_after_trimming_and_lowercasing(client):
    for _ in range(LIMIT):
        await login(client, "  OWNER@example.com ", "wrong-password")

    assert (await login(client, "owner@example.com", PILOT_PASSWORD)).status_code == 401


async def test_an_unknown_and_a_huge_and_a_nul_email_are_handled(client):
    assert (await login(client, "nobody@example.com", "x")).status_code == 401
    assert (await login(client, "a" * 5000 + "@example.com", "x")).status_code == 401
    assert (await login(client, "a\x00b@example.com", "x")).status_code == 401


async def test_the_tick_deletes_failures_older_than_the_window(client, db_session):
    old = datetime.now(UTC) - timedelta(minutes=get_settings().login_lockout_minutes + 1)
    db_session.add(LoginAttempt(email="a@example.com", ip="1.1.1.1", created_at=old))
    db_session.add(LoginAttempt(email="b@example.com", ip="1.1.1.1"))
    await db_session.flush()

    response = await client.post(
        "/cron/tick", headers={"X-Cron-Secret": get_settings().cron_secret}
    )

    assert response.status_code == 200
    assert (await db_session.scalars(select(LoginAttempt.email))).all() == ["b@example.com"]
