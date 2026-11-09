"""Pushes for a class that was cancelled or moved (step 68c)."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import update

from app.models import ClassSession, Participant, Rsvp, Tenant, User
from tests.test_push_outbox import outbox
from tests.test_series_edit import create as create_series
from tests.test_series_edit import patch as patch_series
from tests.test_series_end import end, started
from tests.test_series_generation import sessions_of
from tests.test_waitlist import a_session, extra_member, rsvp


async def future_session(db_session, studio, capacity=10):
    """A booking class two days from now (the notices skip classes that have started)."""
    sid = await a_session(db_session, studio, capacity=capacity)
    start = datetime.now(UTC) + timedelta(days=2)
    await db_session.execute(
        update(ClassSession)
        .where(ClassSession.id == sid)
        .values(starts_at=start, ends_at=start + timedelta(hours=1))
    )
    db_session.expire_all()
    return sid


async def one_of_each(client, two_tenants, db_session, sid, capacity_one=False):
    """ann is going, bob is going or waiting, cat is maybe, dan is not going."""
    a = two_tenants.a
    ids = {}
    for name, status in [
        ("ann", "going"),
        ("bob", "going"),
        ("cat", "maybe"),
        ("dan", "not_going"),
    ]:
        ids[name] = await extra_member(db_session, a, name)
        await rsvp(client, two_tenants, a, ids[name], sid, status)
    return ids


def act(client, two_tenants, method, path, **kw):
    a = two_tenants.a
    return client.request(method, path, headers=two_tenants.headers(a.users["owner"], a.id), **kw)


async def test_cancelling_tells_going_waiting_and_maybe_but_not_not_going(
    client, two_tenants, db_session
):
    a = two_tenants.a
    sid = await future_session(db_session, a, capacity=1)
    ids = await one_of_each(client, two_tenants, db_session, sid)  # bob is on the waiting list

    response = await act(client, two_tenants, "POST", f"/sessions/{sid}/cancel")

    assert response.status_code == 200
    rows = await outbox(db_session)
    assert {r.user_id for r in rows} == {ids["ann"], ids["bob"], ids["cat"]}
    assert {r.title for r in rows} == {"Class cancelled"}
    assert all(" was cancelled." in r.body for r in rows)
    assert {r.data["type"] for r in rows} == {"class_cancelled"}
    assert {r.data["session_id"] for r in rows} == {str(sid)}


async def test_cancelling_again_tells_nobody_twice(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await future_session(db_session, a)
    await one_of_each(client, two_tenants, db_session, sid)
    await act(client, two_tenants, "POST", f"/sessions/{sid}/cancel")
    first = len(await outbox(db_session))

    again = await act(client, two_tenants, "POST", f"/sessions/{sid}/cancel")

    assert again.status_code == 200
    assert len(await outbox(db_session)) == first == 3


async def test_a_class_that_has_started_tells_nobody(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await future_session(db_session, a)
    await one_of_each(client, two_tenants, db_session, sid)
    start = datetime.now(UTC) - timedelta(hours=1)
    await db_session.execute(
        update(ClassSession)
        .where(ClassSession.id == sid)
        .values(starts_at=start, ends_at=start + timedelta(hours=2))
    )

    await act(client, two_tenants, "POST", f"/sessions/{sid}/cancel")

    assert await outbox(db_session) == []


async def test_a_person_without_an_account_is_not_told(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await future_session(db_session, a)
    kid = Participant(tenant_id=a.id, user_id=None, name="Kid")
    db_session.add(kid)
    await db_session.flush()
    db_session.add(Rsvp(tenant_id=a.id, session_id=sid, participant_id=kid.id, status="going"))
    await db_session.flush()

    await act(client, two_tenants, "POST", f"/sessions/{sid}/cancel")

    assert await outbox(db_session) == []


async def test_the_text_is_in_the_recipients_language(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await future_session(db_session, a)
    (await db_session.get(User, a.users["member"])).locale = "he"
    await rsvp(client, two_tenants, a, "member", sid, "going")

    await act(client, two_tenants, "POST", f"/sessions/{sid}/cancel")

    [row] = await outbox(db_session)
    assert row.title == "השיעור בוטל"
    assert row.body.endswith("בוטל.")


async def test_moving_the_start_tells_everyone_the_new_time(client, two_tenants, db_session):
    a = two_tenants.a
    (await db_session.get(Tenant, a.id)).timezone = "Asia/Jerusalem"
    sid = await future_session(db_session, a)
    ids = await one_of_each(client, two_tenants, db_session, sid)
    new_start = (datetime.now(UTC) + timedelta(days=3)).replace(
        hour=15, minute=0, second=0, microsecond=0
    )
    local = new_start.astimezone(ZoneInfo("Asia/Jerusalem"))

    response = await act(
        client,
        two_tenants,
        "PATCH",
        f"/sessions/{sid}",
        json={
            "starts_at": new_start.isoformat(),
            "ends_at": (new_start + timedelta(hours=1)).isoformat(),
        },
    )

    assert response.status_code == 200
    rows = await outbox(db_session)
    assert {r.user_id for r in rows} == {ids["ann"], ids["bob"], ids["cat"]}
    assert {r.title for r in rows} == {"Class time changed"}
    assert all(r.body.endswith(f" moved to {local:%d.%m %H:%M}.") for r in rows)
    assert {r.data["type"] for r in rows} == {"class_moved"}


async def test_only_the_start_time_is_news(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await future_session(db_session, a)
    await one_of_each(client, two_tenants, db_session, sid)
    session_row = await db_session.get(ClassSession, sid)
    later_end = (session_row.ends_at + timedelta(hours=1)).isoformat()

    for payload in [
        {"ends_at": later_end},
        {"preview": "Bring a mat."},
        {"coach_id": str(a.users["owner"])},
    ]:
        response = await act(client, two_tenants, "PATCH", f"/sessions/{sid}", json=payload)
        assert response.status_code == 200, response.text

    assert await outbox(db_session) == []


async def test_a_series_edit_gives_one_push_per_person_for_all_their_moved_classes(
    client, two_tenants, db_session
):
    a = two_tenants.a
    series_id = await create_series(client, two_tenants, db_session)
    first, second = [s.id for s in (await sessions_of(db_session, series_id))[:2]]
    for sid in (first, second):
        await rsvp(client, two_tenants, a, "member", sid, "going")

    response = await patch_series(
        client, two_tenants, a, "owner", series_id, {"start_time": "05:30:00"}
    )

    assert response.status_code == 200, response.text
    [row] = await outbox(db_session)
    assert row.user_id == a.users["member"]
    assert (row.title, row.body) == ("Class times changed", "2 of your classes changed time.")
    assert row.data["type"] == "class_moved"
    assert sorted(row.data["session_ids"]) == sorted(str(i) for i in (first, second))


async def test_a_series_edit_that_moves_nothing_tells_nobody(client, two_tenants, db_session):
    a = two_tenants.a
    series_id = await create_series(client, two_tenants, db_session)
    first = (await sessions_of(db_session, series_id))[0].id
    await rsvp(client, two_tenants, a, "member", first, "going")

    response = await patch_series(
        client, two_tenants, a, "owner", series_id, {"coach_id": str(a.users["owner"])}
    )

    assert response.status_code == 200
    assert await outbox(db_session) == []


async def test_ending_a_series_tells_the_people_in_the_classes_it_cancels(
    client, two_tenants, db_session
):
    a = two_tenants.a
    series_id, _, future = await started(client, two_tenants, db_session)
    for sid in future[:2]:
        await rsvp(client, two_tenants, a, "member", sid, "going")

    response = await end(client, two_tenants, a, "owner", series_id)

    assert response.status_code == 200
    [row] = await outbox(db_session)
    assert (row.title, row.body) == ("Classes cancelled", "2 of your classes were cancelled.")
    assert row.data["type"] == "class_cancelled"


async def test_a_failed_change_leaves_no_notice(client, two_tenants, db_session):
    a = two_tenants.a
    sid = await future_session(db_session, a)
    await rsvp(client, two_tenants, a, "member", sid, "going")
    session_row = await db_session.get(ClassSession, sid)

    # ends before it starts: refused, nothing changed, nobody told
    response = await act(
        client,
        two_tenants,
        "PATCH",
        f"/sessions/{sid}",
        json={"starts_at": (session_row.ends_at + timedelta(hours=1)).isoformat()},
    )

    assert response.status_code == 422
    assert await outbox(db_session) == []
