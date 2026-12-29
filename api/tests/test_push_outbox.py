"""Push notifications: the outbox rows a waitlist promotion writes, and the tick that sends them
(step 68b)."""

import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
from sqlalchemy import select

from app.config import get_settings
from app.models import (
    ClassSession,
    Participant,
    PushOutbox,
    PushToken,
    RefreshToken,
    Rsvp,
    Tenant,
    User,
)
from app.push import MAX_ATTEMPTS, ExpoSender, PushMessage, send_pending
from tests.test_account_deletion import delete_me, login, with_password
from tests.test_waitlist import a_session, extra_member, rsvp

SECRET = {"X-Cron-Secret": get_settings().cron_secret}
TOKEN = "ExponentPushToken[aaaaaaaaaaaaaaaaaaaaaa]"


async def tick(client):
    response = await client.post("/cron/tick", headers=SECRET)
    assert response.status_code == 200
    return response.json()


async def outbox(db_session):
    return (
        await db_session.scalars(
            select(PushOutbox)
            .order_by(PushOutbox.created_at)
            .execution_options(populate_existing=True)
        )
    ).all()


async def promoted_member(client, two_tenants, db_session, locale=None):
    """A full class: ann holds the seat, the seeded member waits, then ann cancels. Returns the
    session id; the member has just been promoted."""
    a = two_tenants.a
    sid = await a_session(db_session, a, capacity=1)
    ann = await extra_member(db_session, a, "ann")
    if locale:
        (await db_session.get(User, a.users["member"])).locale = locale
    await rsvp(client, two_tenants, a, ann, sid, "going")
    assert (await rsvp(client, two_tenants, a, "member", sid, "going")).json()[
        "status"
    ] == "waitlist"
    await rsvp(client, two_tenants, a, ann, sid, "not_going")
    return sid


async def give_phone(db_session, user_id, token=TOKEN, live=True):
    db_session.add(PushToken(user_id=user_id, token=token, platform="ios"))
    if live:
        db_session.add(
            RefreshToken(
                user_id=user_id,
                family_id=uuid.uuid4(),
                token_hash=uuid.uuid4().hex,
                expires_at=datetime.now(UTC) + timedelta(days=1),
            )
        )
    await db_session.flush()


# --- the outbox row ---


async def test_a_promotion_queues_one_push_for_the_promoted_person(client, two_tenants, db_session):
    a = two_tenants.a
    (await db_session.get(Tenant, a.id)).timezone = "Asia/Jerusalem"
    sid = await promoted_member(client, two_tenants, db_session)

    [row] = await outbox(db_session)

    assert row.user_id == a.users["member"]
    assert row.title == "You're in!"
    assert "A seat opened up in class " in row.body  # the class name, then the studio-local time
    starts_at = await db_session.scalar(select(ClassSession.starts_at).where(ClassSession.id == sid))
    local = starts_at.astimezone(ZoneInfo("Asia/Jerusalem"))
    assert row.body.endswith(f" on {local:%d.%m %H:%M}.")
    assert row.data == {"type": "waitlist_promoted", "session_id": str(sid)}
    assert (row.sent_at, row.attempts) == (None, 0)


async def test_the_text_is_in_the_recipients_language(client, two_tenants, db_session):
    await promoted_member(client, two_tenants, db_session, locale="he")

    [row] = await outbox(db_session)

    assert row.title == "יש לך מקום!"
    assert "התפנה מקום בשיעור" in row.body


async def test_a_push_after_a_language_change_is_in_the_new_language(
    client, two_tenants, db_session
):
    a = two_tenants.a
    response = await client.patch(
        "/me", json={"locale": "he"}, headers=two_tenants.headers(a.users["member"], a.id)
    )
    assert response.status_code == 200

    await promoted_member(client, two_tenants, db_session)

    assert (await outbox(db_session))[0].title == "יש לך מקום!"


async def test_an_unknown_language_gets_english(client, two_tenants, db_session):
    await promoted_member(client, two_tenants, db_session, locale="xx")

    assert (await outbox(db_session))[0].title == "You're in!"


async def test_nothing_is_queued_when_nobody_is_promoted(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await a_session(db_session, a, capacity=1)
    ann = await extra_member(db_session, a, "ann")
    await rsvp(client, two_tenants, a, ann, sid, "going")
    await rsvp(client, two_tenants, a, "member", sid, "going")  # waits; no seat has freed up

    assert await outbox(db_session) == []


async def test_a_person_without_an_account_gets_no_push(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await a_session(db_session, a, capacity=1)
    ann = await extra_member(db_session, a, "ann")
    await rsvp(client, two_tenants, a, ann, sid, "going")
    kid = Participant(tenant_id=a.id, user_id=None, name="Kid")
    db_session.add(kid)
    await db_session.flush()
    db_session.add(
        Rsvp(
            tenant_id=a.id,
            session_id=sid,
            participant_id=kid.id,
            status="waitlist",
            waitlisted_at=datetime.now(UTC),
        )
    )
    await db_session.flush()

    await rsvp(client, two_tenants, a, ann, sid, "not_going")  # the kid is promoted

    assert await outbox(db_session) == []


async def test_a_rolled_back_promotion_leaves_no_row(client, two_tenants, db_session):
    from app.bookings import promote_waitlist

    a = two_tenants.a
    sid = await a_session(db_session, a, capacity=1)
    await rsvp(client, two_tenants, a, "member", sid, "going")
    ann = await extra_member(db_session, a, "ann")
    await rsvp(client, two_tenants, a, ann, sid, "going")  # waits
    await db_session.execute(Rsvp.__table__.delete().where(Rsvp.status == "going"))

    try:
        async with db_session.begin_nested():
            await promote_waitlist(db_session, sid, 1)
            raise RuntimeError("the request failed after the promotion")
    except RuntimeError:
        pass

    assert await outbox(db_session) == []


# --- the tick ---


async def test_a_tick_sends_the_push_once(client, two_tenants, db_session, push_sender):
    a = two_tenants.a
    await promoted_member(client, two_tenants, db_session)
    await give_phone(db_session, a.users["member"])

    first = await tick(client)
    second = await tick(client)

    assert first["pushes_sent"] == 1
    assert second["pushes_sent"] == 0
    assert [(m.to, m.title) for m in push_sender.sent] == [(TOKEN, "You're in!")]
    assert (await outbox(db_session))[0].sent_at is not None


async def test_every_phone_of_the_person_gets_it(client, two_tenants, db_session, push_sender):
    a = two_tenants.a
    await promoted_member(client, two_tenants, db_session)
    await give_phone(db_session, a.users["member"])
    await give_phone(db_session, a.users["member"], token="ExponentPushToken[second]")

    result = await tick(client)

    assert result["pushes_sent"] == 1  # one notification, two phones
    assert {m.to for m in push_sender.sent} == {TOKEN, "ExponentPushToken[second]"}


async def test_a_failed_send_keeps_the_row_and_the_next_tick_retries(
    client, two_tenants, db_session, push_sender
):
    a = two_tenants.a
    await promoted_member(client, two_tenants, db_session)
    await give_phone(db_session, a.users["member"])
    push_sender.fail = True

    failed = await tick(client)
    [row] = await outbox(db_session)
    assert failed["pushes_sent"] == 0
    assert (row.sent_at, row.attempts) == (None, 1)
    assert "Expo is down" in row.last_error

    push_sender.fail = False
    assert (await tick(client))["pushes_sent"] == 1
    [row] = await outbox(db_session)
    assert (row.sent_at is not None, row.attempts, row.last_error) == (True, 1, None)


async def test_after_five_failures_it_stops_trying(client, two_tenants, db_session, push_sender):
    a = two_tenants.a
    await promoted_member(client, two_tenants, db_session)
    await give_phone(db_session, a.users["member"])
    push_sender.fail = True

    for _ in range(MAX_ATTEMPTS + 2):
        await tick(client)

    [row] = await outbox(db_session)
    assert (row.sent_at, row.attempts) == (None, MAX_ATTEMPTS)


async def test_a_token_expo_calls_dead_is_deleted(client, two_tenants, db_session, push_sender):
    a = two_tenants.a
    await promoted_member(client, two_tenants, db_session)
    await give_phone(db_session, a.users["member"])
    await give_phone(db_session, a.users["member"], token="ExponentPushToken[alive]", live=False)
    push_sender.answers[TOKEN] = "DeviceNotRegistered"

    result = await tick(client)

    left = (await db_session.scalars(select(PushToken.token))).all()
    assert left == ["ExponentPushToken[alive]"]
    assert result["pushes_sent"] == 1  # the other phone got it


async def test_a_person_with_no_live_login_is_skipped(client, two_tenants, db_session, push_sender):
    a = two_tenants.a
    await promoted_member(client, two_tenants, db_session)
    await give_phone(db_session, a.users["member"], live=False)  # logged out, token left behind

    result = await tick(client)

    [row] = await outbox(db_session)
    assert (result["pushes_sent"], push_sender.sent) == (0, [])
    assert (row.sent_at is not None, row.last_error) == (True, "no_device")  # not retried forever


async def test_a_person_with_no_phone_is_skipped(client, two_tenants, db_session, push_sender):
    await promoted_member(client, two_tenants, db_session)

    result = await tick(client)

    assert (result["pushes_sent"], push_sender.sent) == (0, [])
    assert (await outbox(db_session))[0].last_error == "no_device"


async def test_two_ticks_at_once_never_take_the_same_row(committed_engine, push_sender):
    from sqlalchemy.ext.asyncio import AsyncSession

    async with AsyncSession(committed_engine) as first, AsyncSession(committed_engine) as second:
        user_id = await first.scalar(select(User.id).limit(1))
        first.add(PushOutbox(user_id=user_id, title="t", body="b"))
        await first.commit()
        # the first tick has taken the row and is still working on it...
        await first.scalar(select(PushOutbox.id).with_for_update())

        sent = await send_pending(second, push_sender)  # ...so the second finds nothing to take

    assert (sent, push_sender.sent) == (0, [])


async def test_deleting_the_account_erases_their_queued_pushes(client, two_tenants, db_session):
    a = two_tenants.a
    await promoted_member(client, two_tenants, db_session)
    _, email = await with_password(db_session, a, "member")
    access, _ = await login(client, email)

    assert (await delete_me(client, access)).status_code == 204

    assert await outbox(db_session) == []


# --- talking to Expo ---


async def test_the_expo_sender_posts_the_messages_and_reads_the_tickets(monkeypatch):
    seen = []

    def expo(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "data": [
                    {"status": "ok"},
                    {
                        "status": "error",
                        "message": "gone",
                        "details": {"error": "DeviceNotRegistered"},
                    },
                    {"status": "error", "message": "too big"},
                ]
            },
        )

    real = httpx.AsyncClient
    monkeypatch.setattr(
        "app.push.httpx.AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(expo), **kw),
    )
    messages = [PushMessage(f"ExponentPushToken[{i}]", "T", "B", {"k": i}) for i in range(3)]

    answers = await ExpoSender("https://expo.test/send", "secret").send(messages)

    assert answers == [None, "DeviceNotRegistered", "too big"]
    [request] = seen
    assert request.headers["authorization"] == "Bearer secret"
    assert request.read() == (
        b'[{"to":"ExponentPushToken[0]","title":"T","body":"B","data":{"k":0}},'
        b'{"to":"ExponentPushToken[1]","title":"T","body":"B","data":{"k":1}},'
        b'{"to":"ExponentPushToken[2]","title":"T","body":"B","data":{"k":2}}]'
    )


async def test_an_expo_outage_raises(monkeypatch):
    real = httpx.AsyncClient
    monkeypatch.setattr(
        "app.push.httpx.AsyncClient",
        lambda **kw: real(transport=httpx.MockTransport(lambda r: httpx.Response(503)), **kw),
    )

    try:
        await ExpoSender("https://expo.test/send", None).send([PushMessage("t", "T", "B", {})])
    except httpx.HTTPStatusError:
        return
    raise AssertionError("a 503 from Expo must raise")
