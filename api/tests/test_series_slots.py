"""A weekly class that is moved by hand keeps its slot, so the top-up does not fill the old one
again (step 69), and a rule change moves the slots with it."""

from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from app.models import ClassSession
from tests.test_cron import tick
from tests.test_series_edit import create, patch, patch_session
from tests.test_series_generation import extend, sessions_of


async def starts(db_session, series_id):
    db_session.expire_all()
    return [s.starts_at for s in await sessions_of(db_session, series_id)]


async def move(client, two_tenants, session, new_start):
    response = await patch_session(
        client,
        two_tenants,
        session.id,
        {
            "starts_at": new_start.isoformat(),
            "ends_at": (new_start + timedelta(hours=1)).isoformat(),
        },
    )
    assert response.status_code == 200, response.text


async def test_a_generated_session_fills_its_own_slot(client, two_tenants, db_session):
    series_id = await create(client, two_tenants, db_session)

    rows = await sessions_of(db_session, series_id)

    assert len(rows) == 4
    assert all(s.series_slot == s.starts_at for s in rows)


async def test_a_class_moved_to_another_time_is_not_replaced(client, two_tenants, db_session):
    a = two_tenants.a
    series_id = await create(client, two_tenants, db_session)
    first, *_ = await sessions_of(db_session, series_id)
    old, new = first.starts_at, first.starts_at.replace(hour=9)
    await move(client, two_tenants, first, new)
    before = await starts(db_session, series_id)

    assert (await extend(client, two_tenants, a, "owner", series_id)).json() == {"created": 0}
    assert (await tick(client)).json()["created"] == 0

    after = await starts(db_session, series_id)
    assert after == before and new in after and old not in after
    assert len(after) == 4


async def test_a_class_moved_to_another_day_is_not_replaced(client, two_tenants, db_session):
    a = two_tenants.a
    series_id = await create(client, two_tenants, db_session)
    first, *_ = await sessions_of(db_session, series_id)
    await move(client, two_tenants, first, first.starts_at + timedelta(days=1))

    assert (await extend(client, two_tenants, a, "owner", series_id)).json() == {"created": 0}

    assert len(await starts(db_session, series_id)) == 4


async def test_moving_a_class_leaves_its_slot_alone(client, two_tenants, db_session):
    series_id = await create(client, two_tenants, db_session)
    first, *_ = await sessions_of(db_session, series_id)
    slot = first.series_slot
    await move(client, two_tenants, first, first.starts_at.replace(hour=9))

    db_session.expire_all()
    row = (await sessions_of(db_session, series_id))[0]

    assert row.series_slot == slot and row.starts_at != slot


async def test_a_new_rule_moves_the_classes_and_the_slots_but_not_a_hand_moved_class(
    client, two_tenants, db_session
):
    a = two_tenants.a
    series_id = await create(client, two_tenants, db_session)
    first, *_ = await sessions_of(db_session, series_id)
    hand_moved = first.starts_at.replace(hour=9)
    await move(client, two_tenants, first, hand_moved)

    response = await patch(client, two_tenants, a, "owner", series_id, {"start_time": "07:30"})
    assert response.status_code == 200
    assert (await extend(client, two_tenants, a, "owner", series_id)).json() == {"created": 0}
    assert (await tick(client)).json()["created"] == 0

    db_session.expire_all()
    rows = await sessions_of(db_session, series_id)
    assert len(rows) == 4  # no second class on the day of the hand-moved one
    assert sorted(s.starts_at.time() for s in rows) == [
        time(7, 30),
        time(7, 30),
        time(7, 30),
        time(9, 0),
    ]  # three follow the rule, the hand-moved one stays at 9:00
    assert all(s.series_slot.time() == time(7, 30) for s in rows)


async def test_the_slots_follow_the_rule_in_the_studios_wall_clock(client, two_tenants, db_session):
    a = two_tenants.a
    series_id = await create(client, two_tenants, db_session)
    await patch(client, two_tenants, a, "owner", series_id, {"start_time": "07:30"})

    db_session.expire_all()
    rows = await sessions_of(db_session, series_id)

    tz = ZoneInfo("UTC")  # the test studios use UTC
    assert all(s.series_slot.astimezone(tz).strftime("%H:%M") == "07:30" for s in rows)


async def test_a_cancelled_class_does_not_get_a_second_class_when_the_rule_changes(
    client, two_tenants, db_session
):
    a = two_tenants.a
    series_id = await create(client, two_tenants, db_session)
    first, *_ = await sessions_of(db_session, series_id)
    first_id = first.id
    await client.post(
        f"/sessions/{first_id}/cancel", headers=two_tenants.headers(a.users["owner"], a.id)
    )
    await patch(client, two_tenants, a, "owner", series_id, {"start_time": "07:30"})

    assert (await extend(client, two_tenants, a, "owner", series_id)).json() == {"created": 0}

    db_session.expire_all()
    rows = await sessions_of(db_session, series_id)
    assert len(rows) == 4
    assert (await db_session.get(ClassSession, first_id)).status == "cancelled"


async def test_a_past_class_keeps_its_slot_when_the_rule_changes(client, two_tenants, db_session):
    a = two_tenants.a
    series_id = await create(client, two_tenants, db_session)
    first, *_ = await sessions_of(db_session, series_id)
    past = datetime.now(UTC) - timedelta(days=3)
    await db_session.execute(
        update(ClassSession)
        .where(ClassSession.id == first.id)
        .values(starts_at=past, ends_at=past + timedelta(hours=1), series_slot=past)
    )
    db_session.expire_all()

    await patch(client, two_tenants, a, "owner", series_id, {"start_time": "07:30"})

    db_session.expire_all()
    row = await db_session.scalar(
        select(ClassSession)
        .where(ClassSession.series_id == series_id)
        .order_by(ClassSession.series_slot)
    )
    assert row.series_slot == past and row.starts_at == past
