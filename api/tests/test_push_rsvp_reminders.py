"""Asking members "Are you coming?" before a class (step 70d)."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.models import ClassSession, ClassTypeGroup, Group, Participant, User
from tests.test_cron import tick
from tests.test_push_outbox import give_phone, outbox
from tests.test_waitlist import a_session, extra_member, rsvp


async def soon_session(db_session, studio, starts_in=timedelta(hours=2), **kwargs):
    """A class that starts `starts_in` from now (default: inside the three-hour window)."""
    sid = await a_session(db_session, studio, **kwargs)
    start = datetime.now(UTC) + starts_in
    await db_session.execute(
        update(ClassSession)
        .where(ClassSession.id == sid)
        .values(starts_at=start, ends_at=start + timedelta(hours=1))
    )
    db_session.expire_all()
    return sid


async def test_people_without_an_answer_are_asked_once(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await soon_session(db_session, a, mode="rsvp", capacity=None)
    maybe_user = await extra_member(db_session, a, "maybe")
    await rsvp(client, two_tenants, a, maybe_user, sid, "maybe")
    going_user = await extra_member(db_session, a, "going")
    await rsvp(client, two_tenants, a, going_user, sid, "going")
    no_user = await extra_member(db_session, a, "nope")
    await rsvp(client, two_tenants, a, no_user, sid, "not_going")

    first = (await tick(client)).json()
    second = (await tick(client)).json()

    assert (first["rsvp_reminders_queued"], second["rsvp_reminders_queued"]) == (1, 0)
    rows = await outbox(db_session)
    # the seeded member, the "maybe" one and the owner (staff are asked too); never the class's own
    # coach, nor going or not going
    assert {r.user_id for r in rows} == {a.users["member"], maybe_user, a.users["owner"]}
    assert {r.title for r in rows} == {"Are you coming?"}
    assert all(r.data == {"type": "class_reminder", "session_id": str(sid)} for r in rows)
    assert (await db_session.get(ClassSession, sid)).rsvp_reminded_at is not None


async def test_the_question_is_in_the_members_language_and_reaches_the_phone(
    client, two_tenants, db_session, push_sender
):
    a = two_tenants.a
    await soon_session(db_session, a)
    (await db_session.get(User, a.users["member"])).locale = "he"
    await give_phone(db_session, a.users["member"])

    result = (await tick(client)).json()

    assert result["pushes_sent"] == 1
    assert [m.title for m in push_sender.sent] == ["באים?"]


async def test_only_members_who_may_see_the_class_are_asked(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await soon_session(db_session, a)
    kids = Group(tenant_id=a.id, name="Kids only")
    db_session.add(kids)
    await db_session.flush()
    class_type_id = await db_session.scalar(
        select(ClassSession.class_type_id).where(ClassSession.id == sid)
    )
    db_session.add(ClassTypeGroup(tenant_id=a.id, class_type_id=class_type_id, group_id=kids.id))
    kid = await extra_member(db_session, a, "kid")
    await db_session.execute(
        update(Participant)
        .where(Participant.tenant_id == a.id, Participant.user_id == kid)
        .values(group_id=kids.id)
    )
    db_session.expire_all()

    await tick(client)

    # the kid, and staff (who see every class) except the class's own coach
    assert {r.user_id for r in await outbox(db_session)} == {kid, a.users["owner"]}


@pytest.mark.parametrize(
    "case", ["too_far", "started", "cancelled", "already_asked", "full_booking_class"]
)
async def test_a_class_that_is_not_due_asks_nobody(client, two_tenants, db_session, case):
    a = two_tenants.a
    starts_in = {"too_far": timedelta(hours=4), "started": -timedelta(minutes=5)}.get(
        case, timedelta(hours=2)
    )
    sid = await soon_session(db_session, a, starts_in=starts_in)
    if case == "cancelled":
        await db_session.execute(
            update(ClassSession).where(ClassSession.id == sid).values(status="cancelled")
        )
    if case == "already_asked":
        await db_session.execute(
            update(ClassSession)
            .where(ClassSession.id == sid)
            .values(rsvp_reminded_at=datetime.now(UTC))
        )
    if case == "full_booking_class":
        holder = await extra_member(db_session, a, "holder")
        await rsvp(client, two_tenants, a, holder, sid, "going")  # capacity is 1
    await db_session.flush()

    result = (await tick(client)).json()

    assert result["rsvp_reminders_queued"] == 0
    assert [r.title for r in await outbox(db_session) if r.title == "Are you coming?"] == []


async def test_a_booking_class_with_a_free_seat_is_asked(client, two_tenants, db_session):
    a = two_tenants.a
    await soon_session(db_session, a, capacity=2)

    assert (await tick(client)).json()["rsvp_reminders_queued"] == 1


async def test_the_expo_message_carries_the_answer_category():
    from app.push import PushMessage, _expo_message

    reminder = PushMessage(
        "t", "x", "y", {"type": "class_reminder", "session_id": str(uuid.uuid4())}
    )
    other = PushMessage("t", "x", "y", {"type": "class_moved"})
    assert _expo_message(reminder)["categoryId"] == "rsvp"
    assert "categoryId" not in _expo_message(other)
