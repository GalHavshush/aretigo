import asyncio
import uuid

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ClassType, ClassTypeGroup, Group, Participant, Tenant
from tests.test_booking_race import auth, booking_session


async def names(db_session, studio) -> list[str]:
    return list(
        await db_session.scalars(
            select(Group.name).where(Group.tenant_id == studio.id).order_by(Group.name)
        )
    )


async def add_group(db_session, studio, name) -> uuid.UUID:
    row = Group(tenant_id=studio.id, name=name)
    db_session.add(row)
    await db_session.flush()
    return row.id


# --- reading ---


async def test_every_studio_starts_with_the_adults_group(client, two_tenants):
    a = two_tenants.a

    response = await client.get("/groups", headers=two_tenants.headers(a.users["member"], a.id))

    assert response.status_code == 200
    assert [g["name"] for g in response.json()] == ["Adults"]


async def test_groups_are_listed_by_name_and_only_the_studios_own(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b
    await add_group(db_session, a, "Teens")
    await add_group(db_session, a, "Kids")
    await add_group(db_session, b, "Seniors")

    response = await client.get("/groups", headers=two_tenants.headers(a.users["coach"], a.id))

    assert [g["name"] for g in response.json()] == ["Adults", "Kids", "Teens"]


async def test_groups_need_a_login(client):
    assert (await client.get("/groups")).status_code == 401


# --- creating and renaming: owner only ---


async def test_an_owner_creates_a_group_in_their_studio(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b

    response = await client.post(
        "/groups",
        json={"name": "  Kids  ", "tenant_id": str(b.id)},  # the body cannot choose the studio
        headers=two_tenants.headers(a.users["owner"], a.id),
    )

    assert response.status_code == 201
    assert response.json()["name"] == "Kids"  # whitespace trimmed
    assert await names(db_session, a) == ["Adults", "Kids"]
    assert await names(db_session, b) == ["Adults"]


@pytest.mark.parametrize("role", ["coach", "member"])
async def test_only_owners_create_rename_or_delete(client, two_tenants, db_session, role):
    a = two_tenants.a
    existing = await add_group(db_session, a, "Kids")
    headers = two_tenants.headers(a.users[role], a.id)

    responses = [
        await client.post("/groups", json={"name": "Teens"}, headers=headers),
        await client.put(f"/groups/{existing}", json={"name": "Teens"}, headers=headers),
        await client.delete(f"/groups/{existing}", headers=headers),
    ]

    assert [r.status_code for r in responses] == [403, 403, 403]
    assert await names(db_session, a) == ["Adults", "Kids"]


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "a\x00b"])
async def test_a_bad_name_is_refused(client, two_tenants, name):
    a = two_tenants.a

    response = await client.post(
        "/groups", json={"name": name}, headers=two_tenants.headers(a.users["owner"], a.id)
    )

    assert response.status_code == 422


async def test_a_name_the_studio_has_is_taken_in_any_letter_case(client, two_tenants):
    a = two_tenants.a
    headers = two_tenants.headers(a.users["owner"], a.id)

    response = await client.post("/groups", json={"name": "ADULTS"}, headers=headers)

    assert response.status_code == 409
    assert response.json() == {"detail": "group_name_taken"}


async def test_two_studios_can_use_the_same_group_name(client, two_tenants):
    b = two_tenants.b

    response = await client.post(
        "/groups", json={"name": "Kids"}, headers=two_tenants.headers(b.users["owner"], b.id)
    )
    other = await client.post(
        "/groups",
        json={"name": "Kids"},
        headers=two_tenants.headers(two_tenants.a.users["owner"], two_tenants.a.id),
    )

    assert (response.status_code, other.status_code) == (201, 201)


async def test_an_owner_renames_a_group(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")

    response = await client.put(
        f"/groups/{kids}",
        json={"name": "Juniors"},
        headers=two_tenants.headers(a.users["owner"], a.id),
    )

    assert response.status_code == 200
    assert response.json() == {"id": str(kids), "name": "Juniors"}


async def test_renaming_to_its_own_name_or_only_its_case_is_fine(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")
    headers = two_tenants.headers(a.users["owner"], a.id)

    same = await client.put(f"/groups/{kids}", json={"name": "Kids"}, headers=headers)
    case = await client.put(f"/groups/{kids}", json={"name": "KIDS"}, headers=headers)

    assert (same.status_code, case.status_code) == (200, 200)


async def test_renaming_to_another_groups_name_is_refused(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")

    response = await client.put(
        f"/groups/{kids}",
        json={"name": "adults"},
        headers=two_tenants.headers(a.users["owner"], a.id),
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "group_name_taken"}


async def test_another_studios_group_is_not_found(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b
    theirs = await add_group(db_session, b, "Seniors")
    headers = two_tenants.headers(a.users["owner"], a.id)

    renamed = await client.put(f"/groups/{theirs}", json={"name": "X"}, headers=headers)
    deleted = await client.delete(f"/groups/{theirs}", headers=headers)

    for response in (renamed, deleted):
        assert response.status_code == 404
        assert response.json() == {"detail": "group_not_found"}
    assert await names(db_session, b) == ["Adults", "Seniors"]


# --- deleting ---


async def test_an_owner_deletes_a_group(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")

    response = await client.delete(
        f"/groups/{kids}", headers=two_tenants.headers(a.users["owner"], a.id)
    )

    assert response.status_code == 204
    assert await names(db_session, a) == ["Adults"]


async def test_the_last_group_cannot_be_deleted(client, two_tenants, db_session):
    a = two_tenants.a
    (only,) = (await db_session.scalars(select(Group.id).where(Group.tenant_id == a.id))).all()

    response = await client.delete(
        f"/groups/{only}", headers=two_tenants.headers(a.users["owner"], a.id)
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "last_group"}
    assert await names(db_session, a) == ["Adults"]


async def test_a_group_with_people_cannot_be_deleted(client, two_tenants, db_session):
    a = two_tenants.a
    await add_group(db_session, a, "Kids")  # so Adults is not the last group
    adults = await db_session.scalar(
        select(Group.id).where(Group.tenant_id == a.id, Group.name == "Adults")
    )

    response = await client.delete(
        f"/groups/{adults}", headers=two_tenants.headers(a.users["owner"], a.id)
    )

    assert response.status_code == 409
    assert response.json() == {"detail": "group_in_use"}
    assert await names(db_session, a) == ["Adults", "Kids"]


async def test_a_group_a_class_type_is_for_cannot_be_deleted(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")  # nobody is in it: only the class type uses it
    row = ClassType(tenant_id=a.id, name="Junior")
    db_session.add(row)
    await db_session.flush()
    db_session.add(ClassTypeGroup(tenant_id=a.id, class_type_id=row.id, group_id=kids))
    await db_session.flush()
    headers = two_tenants.headers(a.users["owner"], a.id)

    refused = await client.delete(f"/groups/{kids}", headers=headers)
    await client.put(
        f"/class-types/{row.id}", json={"name": "Junior", "group_ids": []}, headers=headers
    )
    allowed = await client.delete(f"/groups/{kids}", headers=headers)

    assert (refused.status_code, refused.json()) == (409, {"detail": "group_in_use"})
    assert allowed.status_code == 204


async def test_a_group_can_go_once_its_people_have_moved(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")
    adults = await db_session.scalar(
        select(Group.id).where(Group.tenant_id == a.id, Group.name == "Adults")
    )
    headers = two_tenants.headers(a.users["owner"], a.id)
    for person in await db_session.scalars(
        select(Participant.id).where(Participant.tenant_id == a.id)
    ):
        moved = await client.put(
            f"/participants/{person}/group", json={"group_id": str(kids)}, headers=headers
        )
        assert moved.status_code == 200

    response = await client.delete(f"/groups/{adults}", headers=headers)

    assert response.status_code == 204
    assert await names(db_session, a) == ["Kids"]


async def test_deleting_waits_for_whoever_holds_the_studio_row(
    real_client, committed_engine, wait_for_lock_wait
):
    """Two owners deleting two different groups at once must not both see "one is left": the delete
    takes the studio's row first, so it waits for anyone else already holding it."""
    _, tenant_id, people = await booking_session(committed_engine, capacity=1)
    async with AsyncSession(committed_engine) as db:
        extra = Group(tenant_id=tenant_id, name=f"Kids {uuid.uuid4()}")  # the seed has the starter
        db.add(extra)
        await db.flush()
        extra_id = extra.id
        await db.commit()

    async with AsyncSession(committed_engine) as holder:
        await holder.execute(select(Tenant.id).where(Tenant.id == tenant_id).with_for_update())
        request = asyncio.create_task(
            real_client.delete(f"/groups/{extra_id}", headers=auth(tenant_id, people["owner"]))
        )
        await wait_for_lock_wait(committed_engine, timeout=3)
        assert not request.done()

    assert (await asyncio.wait_for(request, timeout=10)).status_code == 204
    async with AsyncSession(committed_engine) as db:
        left = await db.scalar(
            select(func.count()).select_from(Group).where(Group.tenant_id == tenant_id)
        )
    assert left >= 1
