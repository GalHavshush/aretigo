"""Notes written about a participant outside any class (step 64a)."""

import uuid

import pytest
from sqlalchemy import select

from app.models import ParticipantNote
from tests.test_account_deletion import delete_me, login, with_password
from tests.test_notes import a_session, participant, read_notes, write


def url(participant_id, note_id=None):
    base = f"/participants/{participant_id}/notes"
    return base if note_id is None else f"{base}/{note_id}"


async def add(client, two_tenants, studio, role, participant_id, **body):
    return await client.post(
        url(participant_id),
        json={"body": "Knee is better.", **body},
        headers=two_tenants.headers(studio.users[role], studio.id),
    )


async def row(db_session, note_id):
    return await db_session.scalar(
        select(ParticipantNote)
        .where(ParticipantNote.id == uuid.UUID(note_id))
        .execution_options(populate_existing=True)
    )


@pytest.mark.parametrize("role", ["owner", "coach"])
async def test_staff_adds_a_private_note_with_no_class(client, two_tenants, db_session, role):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")

    response = await add(client, two_tenants, a, role, maya)

    assert response.status_code == 201
    body = response.json()
    assert (body["body"], body["session_id"], body["shared_with_member"]) == (
        "Knee is better.",
        None,
        False,
    )
    assert body["author_id"] == str(a.users[role])
    saved = await row(db_session, body["id"])
    assert (saved.tenant_id, saved.participant_id, saved.session_id) == (a.id, maya, None)


async def test_a_member_cannot_add_edit_or_delete(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    made = (await add(client, two_tenants, a, "coach", maya)).json()
    h = two_tenants.headers(a.users["member"], a.id)

    assert (await client.post(url(maya), json={"body": "x"}, headers=h)).status_code == 403
    assert (
        await client.patch(url(maya, made["id"]), json={"body": "x"}, headers=h)
    ).status_code == 403
    assert (await client.delete(url(maya, made["id"]), headers=h)).status_code == 403


async def test_a_member_reads_the_note_only_once_it_is_shared(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    made = (await add(client, two_tenants, a, "coach", maya)).json()

    assert (await read_notes(client, two_tenants, a, "member", maya)).json() == []

    await client.patch(
        url(maya, made["id"]),
        json={"shared_with_member": True},
        headers=two_tenants.headers(a.users["coach"], a.id),
    )
    seen = (await read_notes(client, two_tenants, a, "member", maya)).json()
    assert [(n["id"], n["body"]) for n in seen] == [(made["id"], "Knee is better.")]
    assert "author_id" not in seen[0]


async def test_a_note_can_be_added_already_shared(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")

    made = (await add(client, two_tenants, a, "coach", maya, shared_with_member=True)).json()

    assert made["shared_with_member"] is True


@pytest.mark.parametrize(
    "body",
    [{"body": ""}, {"body": "   "}, {"body": "x" * 5001}, {"body": "a\u0000b"}, {}],
)
async def test_a_bad_body_is_refused(client, two_tenants, db_session, body):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")

    response = await client.post(
        url(maya), json=body, headers=two_tenants.headers(a.users["coach"], a.id)
    )

    assert response.status_code == 422


async def test_a_flag_that_is_not_a_boolean_is_refused(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")

    response = await add(client, two_tenants, a, "coach", maya, shared_with_member="yes")

    assert response.status_code == 422


async def test_a_participant_of_another_studio_is_not_found(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b
    stranger = await participant(db_session, b, "member")

    response = await add(client, two_tenants, a, "owner", stranger)

    assert (response.status_code, response.json()["detail"]) == (404, "participant_not_found")
    assert await db_session.scalar(select(ParticipantNote.id)) is None


async def test_editing_changes_only_what_is_sent_and_keeps_the_date(
    client, two_tenants, db_session
):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    made = (await add(client, two_tenants, a, "coach", maya, shared_with_member=True)).json()
    h = two_tenants.headers(a.users["coach"], a.id)

    only_text = await client.patch(url(maya, made["id"]), json={"body": " New text "}, headers=h)
    only_flag = await client.patch(
        url(maya, made["id"]), json={"shared_with_member": False}, headers=h
    )

    assert only_text.json()["body"] == "New text"
    assert only_text.json()["shared_with_member"] is True
    assert only_flag.json()["body"] == "New text"
    assert only_flag.json()["shared_with_member"] is False
    assert only_flag.json()["created_at"] == made["created_at"]


@pytest.mark.parametrize("body", [{"body": None}, {"body": ""}, {"shared_with_member": None}])
async def test_an_edit_cannot_blank_the_text_and_null_means_not_sent(
    client, two_tenants, db_session, body
):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    made = (await add(client, two_tenants, a, "coach", maya)).json()

    response = await client.patch(
        url(maya, made["id"]), json=body, headers=two_tenants.headers(a.users["coach"], a.id)
    )

    # null means "not sent", so it is accepted and changes nothing; blank is refused
    assert response.status_code == (422 if body == {"body": ""} else 200)
    assert (await row(db_session, made["id"])).body == "Knee is better."


async def test_a_coach_changes_only_their_own_notes_an_owner_any(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    owners = (await add(client, two_tenants, a, "owner", maya, body="Owner's note")).json()
    coach = two_tenants.headers(a.users["coach"], a.id)
    owner = two_tenants.headers(a.users["owner"], a.id)

    refused = await client.patch(url(maya, owners["id"]), json={"body": "x"}, headers=coach)
    refused_delete = await client.delete(url(maya, owners["id"]), headers=coach)
    allowed = await client.patch(url(maya, owners["id"]), json={"body": "Edited"}, headers=owner)

    assert (refused.status_code, refused.json()["detail"]) == (403, "not_your_note")
    assert refused_delete.status_code == 403
    assert allowed.status_code == 200

    coaches = (await add(client, two_tenants, a, "coach", maya, body="Coach's note")).json()
    by_owner = await client.patch(url(maya, coaches["id"]), json={"body": "Fixed"}, headers=owner)

    assert by_owner.status_code == 200
    assert by_owner.json()["author_id"] == str(a.users["coach"])  # the writer stays the writer
    assert (await client.delete(url(maya, coaches["id"]), headers=owner)).status_code == 204


async def test_delete_removes_the_note(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    made = (await add(client, two_tenants, a, "coach", maya)).json()
    h = two_tenants.headers(a.users["coach"], a.id)

    gone = await client.delete(url(maya, made["id"]), headers=h)
    again = await client.delete(url(maya, made["id"]), headers=h)

    assert gone.status_code == 204
    assert (again.status_code, again.json()["detail"]) == (404, "note_not_found")
    assert (await read_notes(client, two_tenants, a, "coach", maya)).json() == []


async def test_a_note_from_a_report_cannot_be_touched_here(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await a_session(db_session, a)
    maya = await participant(db_session, a, "member")
    await write(
        client,
        two_tenants,
        a,
        "coach",
        sid,
        summary="Guard work.",
        notes=[{"participant_id": str(maya), "body": "In class"}],
    )
    in_report = (await read_notes(client, two_tenants, a, "coach", maya)).json()[0]
    h = two_tenants.headers(a.users["coach"], a.id)

    changed = await client.patch(url(maya, in_report["id"]), json={"body": "x"}, headers=h)
    deleted = await client.delete(url(maya, in_report["id"]), headers=h)

    assert (changed.status_code, changed.json()["detail"]) == (409, "note_belongs_to_report")
    assert deleted.status_code == 409


async def test_the_report_put_does_not_remove_a_note_written_outside_a_class(
    client, two_tenants, db_session
):
    a = two_tenants.a
    sid = await a_session(db_session, a)
    maya = await participant(db_session, a, "member")
    made = (await add(client, two_tenants, a, "coach", maya)).json()

    await write(client, two_tenants, a, "coach", sid, summary="Guard work.", notes=[])

    assert (await row(db_session, made["id"])) is not None


async def test_a_note_cannot_be_reached_through_another_participant_or_studio(
    client, two_tenants, db_session
):
    a, b = two_tenants.a, two_tenants.b
    maya = await participant(db_session, a, "member")
    cody = await participant(db_session, a, "coach")
    made = (await add(client, two_tenants, a, "owner", maya)).json()

    wrong_person = await client.patch(
        url(cody, made["id"]),
        json={"body": "x"},
        headers=two_tenants.headers(a.users["owner"], a.id),
    )
    other_studio = await client.patch(
        url(maya, made["id"]),
        json={"body": "x"},
        headers=two_tenants.headers(b.users["owner"], b.id),
    )

    assert wrong_person.status_code == 404
    assert other_studio.status_code == 404
    assert (await row(db_session, made["id"])).body == "Knee is better."


# --- who wrote it (step 65) ---


async def test_the_author_is_named_on_create_list_and_edit(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    made = (await add(client, two_tenants, a, "coach", maya)).json()
    owner = two_tenants.headers(a.users["owner"], a.id)

    edited = (await client.patch(url(maya, made["id"]), json={"body": "x"}, headers=owner)).json()
    listed = (await read_notes(client, two_tenants, a, "owner", maya)).json()

    assert made["author_name"] == "coach of studio-a"
    assert edited["author_name"] == "coach of studio-a"  # an owner's edit does not take the name
    assert [n["author_name"] for n in listed] == ["coach of studio-a"]
    assert "@" not in str(listed)  # a name, never an email


async def test_a_member_sees_the_author_name_but_not_the_id(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    await add(client, two_tenants, a, "coach", maya, shared_with_member=True)

    seen = (await read_notes(client, two_tenants, a, "member", maya)).json()

    assert len(seen) == 1
    assert seen[0]["author_name"] == "coach of studio-a"
    assert "author_id" not in seen[0]
    assert "@" not in str(seen)


async def test_a_deleted_author_reads_deleted_user(client, two_tenants, db_session):
    a = two_tenants.a
    maya = await participant(db_session, a, "member")
    await add(client, two_tenants, a, "coach", maya)
    _, email = await with_password(db_session, a, "coach")
    access, _ = await login(client, email)
    # Deleting an account erases the notes about the person, not the notes they wrote.
    assert (await delete_me(client, access)).status_code == 204

    listed = (await read_notes(client, two_tenants, a, "owner", maya)).json()

    assert [n["author_name"] for n in listed] == ["Deleted user"]
