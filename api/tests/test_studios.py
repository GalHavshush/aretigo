import asyncio
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import studios
from app.config import get_settings
from app.models import Group, Membership, Participant, RefreshToken, Tenant, User
from app.studios import slug_base
from tests.test_invites import token_in

GOOD = "A-fine-long-password-1"


async def create(client, **fields):
    body = {
        "studio_name": "Flow Yoga",
        "timezone": "Europe/London",
        "locale": "en",
        "name": "Nina New",
        "email": "nina@example.com",
        "password": GOOD,
        "legal_version": get_settings().legal_version,
    }
    return await client.post("/studios", json=body | fields)


async def signed_in(client, response) -> tuple[dict, dict]:
    """Headers for the new owner in their studio, and what `GET /me` says."""
    assert response.status_code == 201, response.text
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    me = (await client.get("/me", headers=headers)).json()
    return headers | {"X-Tenant-Id": me["memberships"][0]["tenant"]["id"]}, me


async def slug_of(client, response) -> str:
    headers, _ = await signed_in(client, response)
    return (await client.get("/tenant", headers=headers)).json()["slug"]


async def rows(session) -> list[int]:
    return [
        await session.scalar(select(func.count()).select_from(model))
        for model in (User, Tenant, Group, Membership, Participant, RefreshToken)
    ]


# --- what is created ---


async def test_a_new_studio_and_its_owner(client, db_session):
    response = await create(
        client, studio_name="  Flow Yoga ", name=" Nina New ", email="Nina@Example.com"
    )

    headers, me = await signed_in(client, response)
    assert (me["email"], me["name"], me["locale"]) == ("nina@example.com", "Nina New", "en")
    assert [m["role"] for m in me["memberships"]] == ["owner"]
    studio = (await client.get("/tenant", headers=headers)).json()
    assert studio["name"] == "Flow Yoga" and studio["slug"] == "flow-yoga"
    assert studio["timezone"] == "Europe/London" and studio["modules"] == []

    assert await rows(db_session) == [1, 1, 1, 1, 1, 1]
    group = await db_session.scalar(select(Group))
    participant = await db_session.scalar(select(Participant))
    assert group.name == "Adults"
    assert participant.group_id == group.id and participant.name == "Nina New"
    membership = await db_session.scalar(select(Membership))
    assert membership.consent_version == get_settings().legal_version
    assert membership.consented_at is not None


async def test_the_owner_can_log_in_again_and_refresh(client):
    tokens = (await create(client)).json()

    login = await client.post("/auth/login", json={"email": "nina@example.com", "password": GOOD})
    assert login.status_code == 200
    refreshed = await client.post("/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert refreshed.status_code == 200


async def test_the_new_owner_can_add_a_class_type_and_invite_someone(client, mailer):
    headers, _ = await signed_in(client, await create(client, locale="he"))

    added = await client.post("/class-types", json={"name": "Yoga"}, headers=headers)
    assert added.status_code == 201
    group = (await client.get("/groups", headers=headers)).json()[0]
    assert group["name"] == "מבוגרים"
    invited = await client.post(
        "/invites",
        json={"email": "coach@example.com", "role": "coach", "group_id": group["id"]},
        headers=headers,
    )
    assert invited.status_code == 201
    assert mailer.sent[0].subject == "הזמנה להצטרף ל-Flow Yoga"  # the studio's language
    assert token_in(mailer.sent[0])


async def test_a_new_studio_sees_nothing_of_another(client, two_tenants):
    headers, _ = await signed_in(client, await create(client))

    people = (await client.get("/members", headers=headers)).json()
    assert [p["name"] for p in people] == ["Nina New"]
    other = headers | {"X-Tenant-Id": str(two_tenants.a.id)}
    assert (await client.get("/tenant", headers=other)).status_code == 403


# --- the slug ---


@pytest.mark.parametrize(
    ("name", "slug"),
    [
        ("Flow Yoga", "flow-yoga"),
        ("  Café -- Flow! 2 ", "cafe-flow-2"),
        ("סטודיו Yoga", "yoga"),
        ("סטודיו גלים", ""),
        ("!!!", ""),
    ],
)
def test_the_slug_a_name_gives(name, slug):
    assert slug_base(name) == slug


async def test_a_taken_or_empty_slug_gets_a_random_ending(client):
    first = await create(client)
    same = await create(client, email="second@example.com")
    hebrew = await create(client, studio_name="סטודיו גלים", email="third@example.com")

    assert await slug_of(client, first) == "flow-yoga"
    taken, empty = await slug_of(client, same), await slug_of(client, hebrew)
    assert taken.startswith("flow-yoga-") and len(taken) == len("flow-yoga-") + 6
    assert empty.startswith("studio-") and len(empty) == len("studio-") + 6


async def test_the_same_name_at_the_same_moment(
    real_client, committed_db, committed_engine, wait_for_lock_wait
):
    async with AsyncSession(committed_engine) as other:
        other.add(Tenant(name="Flow Yoga", slug="flow-yoga", timezone="UTC"))
        await other.flush()  # another studio is taking the slug and has not committed yet
        creating = asyncio.create_task(create(real_client))
        await wait_for_lock_wait(committed_engine, request=creating)
        await other.commit()
    response = await asyncio.wait_for(creating, timeout=15)

    assert (await slug_of(real_client, response)).startswith("flow-yoga-")


# --- refusals ---


@pytest.mark.parametrize(
    ("fields", "code"),
    [
        ({"legal_version": "an-old-one"}, "legal_version_mismatch"),
        ({"timezone": "Mars/Base"}, "invalid_timezone"),
        ({"timezone": ""}, "invalid_timezone"),
        ({"password": "Short-1"}, "password_too_short"),
        ({"password": "no-capital-letter-1"}, "password_needs_uppercase"),
    ],
)
async def test_a_rule_that_is_broken_names_itself_and_creates_nothing(
    client, db_session, fields, code
):
    response = await create(client, **fields)

    assert (response.status_code, response.json()["detail"]) == (422, code)
    assert await rows(db_session) == [0] * 6


@pytest.mark.parametrize(
    "fields",
    [
        {"locale": "fr"},
        {"studio_name": "   "},
        {"studio_name": "x" * 101},
        {"studio_name": "bad\x00name"},
        {"name": ""},
        {"name": "bad\x00name"},
        {"email": "not-an-email"},
        {"email": None},
    ],
)
async def test_a_field_that_is_not_valid_is_a_422(client, db_session, fields):
    assert (await create(client, **fields)).status_code == 422
    assert await rows(db_session) == [0] * 6


async def test_an_email_with_an_account_is_refused_in_any_letter_case(client, db_session):
    assert (await create(client)).status_code == 201

    again = await create(client, studio_name="Another", email="NINA@example.com")

    assert (again.status_code, again.json()["detail"]) == (409, "email_taken")
    assert await rows(db_session) == [1] * 6


async def test_two_requests_with_one_email_at_once_make_one_studio(real_client, committed_engine):
    async with AsyncSession(committed_engine) as db:
        before = await rows(db)

    responses = await asyncio.gather(
        create(real_client), create(real_client, studio_name="Another")
    )

    assert sorted(r.status_code for r in responses) == [201, 409]
    async with AsyncSession(committed_engine) as db:
        assert await rows(db) == [n + 1 for n in before]


async def test_a_failure_at_the_end_leaves_nothing_behind(
    real_client, committed_engine, monkeypatch
):
    async with AsyncSession(committed_engine) as db:
        before = await rows(db)
    written = []

    async def broken(session: AsyncSession, user_id: uuid.UUID) -> str:
        written.extend(await rows(session))
        raise RuntimeError("the database went away")

    monkeypatch.setattr(studios, "issue_refresh_token", broken)

    assert (await create(real_client)).status_code == 500
    assert written == [n + 1 for n in before[:-1]] + [before[-1]]  # all but the login token
    async with AsyncSession(committed_engine) as db:
        assert await rows(db) == before
