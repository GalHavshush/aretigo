"""Every person belongs to exactly one group, and an owner can move them (step 72)."""

import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import Group, Participant, Tenant
from app.seed import PILOT_TENANT, seed


async def starter(db_session, studio) -> uuid.UUID:
    return await db_session.scalar(
        select(Group.id).where(Group.tenant_id == studio.id, Group.name == "Adults")
    )


async def add_group(db_session, studio, name) -> uuid.UUID:
    row = Group(tenant_id=studio.id, name=name)
    db_session.add(row)
    await db_session.flush()
    return row.id


async def person_of(db_session, studio, role) -> uuid.UUID:
    return await db_session.scalar(
        select(Participant.id).where(
            Participant.tenant_id == studio.id, Participant.user_id == studio.users[role]
        )
    )


async def move(client, two_tenants, studio, role, person, group):
    return await client.put(
        f"/participants/{person}/group",
        json={"group_id": str(group)},
        headers=two_tenants.headers(studio.users[role], studio.id),
    )


# --- everyone has a group ---


async def test_everyone_is_created_in_their_studios_group(db_session, two_tenants):
    a = two_tenants.a

    groups = set(
        await db_session.scalars(select(Participant.group_id).where(Participant.tenant_id == a.id))
    )

    assert groups == {await starter(db_session, a)}


async def test_a_person_cannot_be_created_without_a_group(db_session):
    # A studio without any group (the test hook finds none to fill in), so group_id stays empty.
    tenant = Tenant(name="No groups", slug="no-groups", timezone="UTC")
    db_session.add(tenant)
    await db_session.flush()
    db_session.add(Participant(tenant_id=tenant.id, name="Nobody"))

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_a_person_cannot_be_put_in_another_studios_group(db_session, two_tenants):
    theirs = await starter(db_session, two_tenants.b)
    db_session.add(Participant(tenant_id=two_tenants.a.id, name="Wrong", group_id=theirs))

    with pytest.raises(IntegrityError):
        await db_session.flush()


async def test_the_seed_puts_everyone_in_the_starter_group(db_session):
    await seed(db_session)

    rows = await db_session.execute(
        select(Group.name)
        .join(Participant, Participant.group_id == Group.id)
        .join(Tenant, Tenant.id == Participant.tenant_id)
        .where(Tenant.slug == PILOT_TENANT["slug"])
    )
    assert set(rows.scalars()) == {"Adults"}


# --- moving ---


async def test_an_owner_moves_a_person_to_another_group(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")
    member = await person_of(db_session, a, "member")

    response = await move(client, two_tenants, a, "owner", member, kids)

    assert response.status_code == 200
    assert response.json() == {"participant_id": str(member), "group_id": str(kids)}
    assert (await db_session.get(Participant, member, populate_existing=True)).group_id == kids


async def test_moving_someone_into_their_own_group_is_fine(client, two_tenants, db_session):
    a = two_tenants.a
    member = await person_of(db_session, a, "member")

    response = await move(client, two_tenants, a, "owner", member, await starter(db_session, a))

    assert response.status_code == 200


@pytest.mark.parametrize("role", ["coach", "member"])
async def test_only_owners_move_people(client, two_tenants, db_session, role):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")
    member = await person_of(db_session, a, "member")

    response = await move(client, two_tenants, a, role, member, kids)

    assert response.status_code == 403
    assert response.json() == {"detail": "insufficient_role"}
    assert (await db_session.get(Participant, member, populate_existing=True)).group_id != kids


async def test_another_studios_group_or_person_or_an_unknown_one_is_not_found(
    client, two_tenants, db_session
):
    a, b = two_tenants.a, two_tenants.b
    member = await person_of(db_session, a, "member")
    theirs_group = await starter(db_session, b)
    theirs_person = await person_of(db_session, b, "member")
    mine = await starter(db_session, a)

    group = await move(client, two_tenants, a, "owner", member, theirs_group)
    unknown_group = await move(client, two_tenants, a, "owner", member, uuid.uuid4())
    person = await move(client, two_tenants, a, "owner", theirs_person, mine)
    unknown_person = await move(client, two_tenants, a, "owner", uuid.uuid4(), mine)

    assert (group.status_code, group.json()) == (404, {"detail": "group_not_found"})
    assert unknown_group.json() == {"detail": "group_not_found"}
    assert (person.status_code, person.json()) == (404, {"detail": "participant_not_found"})
    assert unknown_person.json() == {"detail": "participant_not_found"}


# --- seeing it ---


async def test_the_staff_search_shows_each_persons_group(client, two_tenants, db_session):
    a = two_tenants.a
    kids = await add_group(db_session, a, "Kids")
    member = await person_of(db_session, a, "member")
    await move(client, two_tenants, a, "owner", member, kids)

    response = await client.get(
        "/participants", headers=two_tenants.headers(a.users["coach"], a.id)
    )

    by_id = {hit["id"]: hit["group_id"] for hit in response.json()}
    assert by_id[str(member)] == str(kids)
    assert by_id[str(await person_of(db_session, a, "owner"))] == str(await starter(db_session, a))
