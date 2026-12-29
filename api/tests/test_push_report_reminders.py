"""Reminding the coach to write a class report (step 68d)."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ClassReport, ClassSession, Participant, PushOutbox, Rsvp, User
from app.push import queue_report_reminders
from tests.test_booking_race import booking_session
from tests.test_cron import tick
from tests.test_push_outbox import give_phone, outbox
from tests.test_waitlist import a_session, rsvp


async def ended_session(client, two_tenants, db_session, ended_ago=timedelta(hours=2), going=True):
    """A class that ended `ended_ago` ago, with the seeded member going (unless `going` is off)."""
    a = two_tenants.a
    sid = await a_session(db_session, a)
    if going:  # answered while the class was still ahead
        await rsvp(client, two_tenants, a, "member", sid, "going")
    end = datetime.now(UTC) - ended_ago
    await db_session.execute(
        update(ClassSession)
        .where(ClassSession.id == sid)
        .values(starts_at=end - timedelta(hours=1), ends_at=end)
    )
    db_session.expire_all()
    return sid


async def test_a_class_without_a_report_reminds_its_coach_once(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await ended_session(client, two_tenants, db_session)

    first = (await tick(client)).json()
    second = (await tick(client)).json()

    assert (first["reminders_queued"], second["reminders_queued"]) == (1, 0)
    [row] = await outbox(db_session)
    assert row.user_id == a.users["coach"]
    assert row.title == "Class report due"
    assert row.body.startswith("You haven't written the report for class ")
    assert row.data == {"type": "report_due", "session_id": str(sid)}
    db_session.expire_all()
    assert (await db_session.get(ClassSession, sid)).report_reminded_at is not None


async def test_the_reminder_is_in_the_coachs_language(client, two_tenants, db_session):
    a = two_tenants.a
    (await db_session.get(User, a.users["coach"])).locale = "he"
    await ended_session(client, two_tenants, db_session)

    await tick(client)

    [row] = await outbox(db_session)
    assert row.title == "דוח שיעור חסר"
    assert "עוד לא כתבת דוח" in row.body


async def test_the_reminder_reaches_the_coachs_phone_in_the_same_tick(
    client, two_tenants, db_session, push_sender
):
    a = two_tenants.a
    await give_phone(db_session, a.users["coach"])
    await ended_session(client, two_tenants, db_session)

    result = (await tick(client)).json()

    assert (result["reminders_queued"], result["pushes_sent"]) == (1, 1)
    assert [m.title for m in push_sender.sent] == ["Class report due"]


async def test_someone_who_attended_without_a_plan_makes_the_class_count(
    client, two_tenants, db_session
):
    a = two_tenants.a
    sid = await ended_session(client, two_tenants, db_session, going=False)
    person = Participant(tenant_id=a.id, user_id=None, name="Walk-in")
    db_session.add(person)
    await db_session.flush()
    db_session.add(
        Rsvp(tenant_id=a.id, session_id=sid, participant_id=person.id, status=None, attended=True)
    )
    await db_session.flush()

    assert (await tick(client)).json()["reminders_queued"] == 1


@pytest.mark.parametrize(
    "case",
    [
        "ended_recently",
        "ended_long_ago",
        "has_a_report",
        "already_reminded",
        "cancelled",
        "nobody_going",
        "only_maybe_and_not_going",
    ],
)
async def test_a_class_that_is_not_due_reminds_nobody(client, two_tenants, db_session, case):
    a = two_tenants.a
    ended_ago = {
        "ended_recently": timedelta(minutes=30),
        "ended_long_ago": timedelta(hours=49),
    }.get(case, timedelta(hours=2))
    sid = await ended_session(
        client,
        two_tenants,
        db_session,
        ended_ago=ended_ago,
        going=case not in ("nobody_going", "only_maybe_and_not_going"),
    )
    if case == "only_maybe_and_not_going":
        await rsvp(client, two_tenants, a, "member", sid, "maybe")
        await rsvp(client, two_tenants, a, "owner", sid, "not_going")
    if case == "has_a_report":
        db_session.add(
            ClassReport(
                session_id=sid,
                tenant_id=a.id,
                author_id=a.users["coach"],
                summary="Done.",
                submitted_at=datetime.now(UTC),
            )
        )
    if case == "already_reminded":
        await db_session.execute(
            update(ClassSession)
            .where(ClassSession.id == sid)
            .values(report_reminded_at=datetime.now(UTC))
        )
    if case == "cancelled":
        await db_session.execute(
            update(ClassSession).where(ClassSession.id == sid).values(status="cancelled")
        )
    await db_session.flush()

    result = (await tick(client)).json()

    assert result["reminders_queued"] == 0
    assert await outbox(db_session) == []


async def test_a_class_a_booking_is_holding_is_left_for_the_next_tick(
    committed_engine, push_sender
):
    session_id, _, people = await booking_session(
        committed_engine, capacity=1, starts_in=timedelta(hours=-3)
    )
    async with AsyncSession(committed_engine) as db:
        member = await db.scalar(
            select(Participant.id).where(Participant.user_id == people["member"])
        )
        tenant_id = await db.scalar(
            select(ClassSession.tenant_id).where(ClassSession.id == session_id)
        )
        db.add(
            Rsvp(tenant_id=tenant_id, session_id=session_id, participant_id=member, status="going")
        )
        await db.commit()

    async with AsyncSession(committed_engine) as holder, AsyncSession(committed_engine) as ticker:
        await holder.execute(
            select(ClassSession.id).where(ClassSession.id == session_id).with_for_update()
        )  # a booking is changing this class right now
        busy = await queue_report_reminders(ticker)
        await ticker.rollback()
    async with AsyncSession(committed_engine) as ticker:
        later = await queue_report_reminders(ticker)
        await ticker.commit()
        rows = (await ticker.scalars(select(PushOutbox))).all()

    assert (busy, later) == (0, 1)
    assert len(rows) == 1
