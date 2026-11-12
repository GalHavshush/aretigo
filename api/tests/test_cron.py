from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update

from app.config import get_settings
from app.models import ClassSeries, ClassSession
from tests.test_series import body, post
from tests.test_series_generation import class_day, create, next_weekday, sessions_of
from tests.test_sessions import add_class_type

SECRET = {"X-Cron-Secret": get_settings().cron_secret}


async def tick(client, headers=SECRET):
    return await client.post("/cron/tick", headers=headers)


async def test_without_the_secret_or_with_a_wrong_one_the_route_looks_absent(
    client, two_tenants, db_session
):
    series_id = await create(client, two_tenants, db_session)
    await db_session.execute(delete(ClassSession).where(ClassSession.series_id == series_id))
    await db_session.commit()

    nothing = await tick(client, {})
    wrong = await tick(client, {"X-Cron-Secret": "nope"})

    assert (nothing.status_code, wrong.status_code) == (404, 404)
    assert await sessions_of(db_session, series_id) == []  # and nothing was created


async def test_a_tick_tops_up_the_series_of_every_studio(client, two_tenants, db_session):
    a_id = await create(client, two_tenants, db_session)
    b = two_tenants.b
    first = next_weekday(class_day())
    made = await post(
        client,
        two_tenants,
        b,
        "owner",
        body(
            await add_class_type(db_session, b),
            first_date=first.isoformat(),
            weekday=first.weekday(),
        ),
    )
    b_id = made.json()["id"]
    await db_session.execute(delete(ClassSession).where(ClassSession.series_id.in_([a_id, b_id])))
    await db_session.commit()

    response = await tick(client)

    assert (response.status_code, response.json()) == (200, {"series": 2, "created": 8, "reminders_queued": 0, "rsvp_reminders_queued": 0, "pushes_sent": 0})
    assert len(await sessions_of(db_session, a_id)) == len(await sessions_of(db_session, b_id)) == 4


async def test_a_second_tick_creates_nothing(client, two_tenants, db_session):
    await create(client, two_tenants, db_session)
    await tick(client)

    again = await tick(client)

    assert again.json()["created"] == 0


async def test_an_ended_series_is_skipped(client, two_tenants, db_session):
    first = next_weekday(class_day())
    series_id = await create(
        client,
        two_tenants,
        db_session,
        first_date=first,
        last_date=(first + timedelta(days=7)).isoformat(),
    )
    await db_session.execute(delete(ClassSession).where(ClassSession.series_id == series_id))
    await db_session.execute(
        update(ClassSeries)
        .where(ClassSeries.id == series_id)
        .values(
            first_date=first - timedelta(weeks=3),
            last_date=datetime.now(UTC).date() - timedelta(days=1),
        )
    )
    await db_session.commit()

    await tick(client)

    assert await sessions_of(db_session, series_id) == []


async def test_a_cancelled_session_is_left_as_it_is(client, two_tenants, db_session):
    series_id = await create(client, two_tenants, db_session)
    cancelled_id = (await sessions_of(db_session, series_id))[1].id
    await db_session.execute(
        update(ClassSession)
        .where(ClassSession.id == cancelled_id)
        .values(status="cancelled", preview="by hand")
    )
    await db_session.commit()

    await tick(client)

    status, preview = (
        await db_session.execute(
            select(ClassSession.status, ClassSession.preview).where(ClassSession.id == cancelled_id)
        )
    ).one()
    assert (status, preview) == ("cancelled", "by hand")
    assert len(await sessions_of(db_session, series_id)) == 4
