"""Walk-ins: people without an account that staff add and list (step 57a)."""

import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.models import Group, Participant
from tests.test_members import put_visit


async def group_of(db_session, studio) -> uuid.UUID:
    return await db_session.scalar(select(Group.id).where(Group.tenant_id == studio.id))


async def add(client, two_tenants, db_session, role="coach", *, studio=None, **fields):
    studio = studio or two_tenants.a
    body = {"name": "Dana Levi", "group_id": str(await group_of(db_session, studio))} | fields
    return await client.post(
        "/participants", json=body, headers=two_tenants.headers(studio.users[role], studio.id)
    )


async def walk_ins(client, two_tenants, role):
    studio = two_tenants.a
    return await client.get(
        "/participants/walk-ins", headers=two_tenants.headers(studio.users[role], studio.id)
    )


async def test_a_member_cannot_add_or_list(client, two_tenants, db_session):
    assert (await add(client, two_tenants, db_session, "member")).status_code == 403
    assert (await walk_ins(client, two_tenants, "member")).status_code == 403


@pytest.mark.parametrize("role", ["coach", "owner"])
async def test_staff_add_a_walk_in_without_an_account(client, two_tenants, db_session, role):
    response = await add(client, two_tenants, db_session, role, name="  Dana Levi ")

    assert response.status_code == 201
    row = await db_session.get(Participant, uuid.UUID(response.json()["id"]))
    assert (row.name, row.user_id, row.tenant_id, row.email) == (
        "Dana Levi",
        None,
        two_tenants.a.id,
        None,
    )


async def test_the_email_is_lowercased_and_checked(client, two_tenants, db_session):
    ok = await add(client, two_tenants, db_session, "owner", email="Dana@Example.COM")
    bad = await add(client, two_tenants, db_session, "owner", email="not-an-email")

    assert ok.json()["email"] == "dana@example.com"
    assert bad.status_code == 422


async def test_a_coach_response_hides_the_email(client, two_tenants, db_session):
    response = await add(client, two_tenants, db_session, "coach", email="dana@example.com")

    assert response.json()["email"] is None


async def test_a_group_of_another_studio_is_refused(client, two_tenants, db_session):
    other = str(await group_of(db_session, two_tenants.b))

    response = await add(client, two_tenants, db_session, group_id=other)

    assert (response.status_code, response.json()) == (422, {"detail": "invalid_group"})


@pytest.mark.parametrize("name", ["", "   ", "a\x00b"])
async def test_a_blank_name_or_a_nul_is_refused(client, two_tenants, db_session, name):
    assert (await add(client, two_tenants, db_session, name=name)).status_code == 422


async def test_the_list_shows_walk_ins_only_and_emails_to_owners(client, two_tenants, db_session):
    await add(client, two_tenants, db_session, name="Zed", email="zed@example.com")
    await add(client, two_tenants, db_session, name="Amy")
    await add(client, two_tenants, db_session, studio=two_tenants.b, role="coach", name="Other")
    removed = Participant(
        tenant_id=two_tenants.a.id,
        name="Deleted user",
        group_id=await group_of(db_session, two_tenants.a),
        removed_at=datetime.now(UTC),
    )
    db_session.add(removed)
    await db_session.flush()

    as_owner = (await walk_ins(client, two_tenants, "owner")).json()
    as_coach = (await walk_ins(client, two_tenants, "coach")).json()

    assert [p["name"] for p in as_owner] == [
        "Amy",
        "Zed",
    ]  # by name; accounts, removed, other studio out
    assert [p["email"] for p in as_owner] == [None, "zed@example.com"]
    assert [p["email"] for p in as_coach] == [None, None]


async def test_the_list_has_the_last_visit_of_a_walk_in(client, two_tenants, db_session):
    came = (await add(client, two_tenants, db_session, name="Amy")).json()["id"]
    await add(client, two_tenants, db_session, name="Zed")
    _, latest = await put_visit(db_session, two_tenants.a, uuid.UUID(came), 3)
    await put_visit(db_session, two_tenants.a, uuid.UUID(came), 10)

    amy, zed = (await walk_ins(client, two_tenants, "coach")).json()

    assert datetime.fromisoformat(amy["last_visit"]) == latest
    assert (zed["name"], zed["last_visit"]) == ("Zed", None)


async def test_a_walk_in_is_found_by_the_search_without_an_email(client, two_tenants, db_session):
    await add(client, two_tenants, db_session, name="Findable", email="f@example.com")
    studio = two_tenants.a

    hits = (
        await client.get(
            "/participants",
            params={"q": "findable"},
            headers=two_tenants.headers(studio.users["owner"], studio.id),
        )
    ).json()

    assert [set(h) for h in hits] == [{"id", "name", "group_id"}]


async def set_email(client, two_tenants, role, person, email="New@Example.com", studio=None):
    studio = studio or two_tenants.a
    return await client.put(
        f"/participants/{person}/email",
        json={"email": email},
        headers=two_tenants.headers(studio.users[role], studio.id),
    )


async def test_an_owner_fills_in_the_email_of_a_walk_in_listed_without_one(
    client, two_tenants, db_session
):
    person = (await add(client, two_tenants, db_session, name="No Email")).json()["id"]

    response = await set_email(client, two_tenants, "owner", person)

    assert (response.status_code, response.json()["email"]) == (200, "new@example.com")
    listed = (await walk_ins(client, two_tenants, "owner")).json()
    assert [(p["name"], p["email"]) for p in listed] == [("No Email", "new@example.com")]


async def test_only_an_owner_sets_the_email(client, two_tenants, db_session):
    person = (await add(client, two_tenants, db_session)).json()["id"]

    assert (await set_email(client, two_tenants, "coach", person)).status_code == 403
    assert (await set_email(client, two_tenants, "owner", person, email="nope")).status_code == 422


async def test_only_a_walk_in_of_this_studio_has_an_email(client, two_tenants, db_session):
    account = await db_session.scalar(
        select(Participant.id).where(
            Participant.tenant_id == two_tenants.a.id,
            Participant.user_id == two_tenants.a.users["member"],
        )
    )
    foreign = (
        await add(client, two_tenants, db_session, studio=two_tenants.b, role="coach")
    ).json()["id"]

    for target in (account, foreign, uuid.uuid4()):
        response = await set_email(client, two_tenants, "owner", target)
        assert (response.status_code, response.json()) == (404, {"detail": "participant_not_found"})
