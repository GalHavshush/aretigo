import uuid
from datetime import UTC, date, datetime, time, timedelta

import pytest

from app.models import ClassSeries, ClassSession, ClassType, Tenant


def owner(two_tenants, studio):
    return two_tenants.headers(studio.users["owner"], studio.id)


async def booking_class(db_session, studio, *, starts_in=timedelta(days=2), status="scheduled"):
    ct = ClassType(tenant_id=studio.id, name=f"c {uuid.uuid4()}", attendance_mode="booking")
    db_session.add(ct)
    await db_session.flush()
    start = datetime.now(UTC) + starts_in
    db_session.add(
        ClassSession(
            tenant_id=studio.id,
            class_type_id=ct.id,
            coach_id=studio.users["coach"],
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            status=status,
        )
    )
    await db_session.flush()
    return ct


async def with_booking(db_session, studio):
    (await db_session.get(Tenant, studio.id)).modules = ["booking"]
    await db_session.flush()


async def test_an_owner_changes_name_timezone_and_modules(client, two_tenants, db_session):
    a = two_tenants.a

    response = await client.patch(
        "/tenant",
        json={"name": "  New name ", "timezone": "Asia/Jerusalem", "modules": ["booking"]},
        headers=owner(two_tenants, a),
    )

    assert response.status_code == 200
    assert response.json() == {
        "id": str(a.id),
        "name": "New name",
        "slug": "studio-a",
        "timezone": "Asia/Jerusalem",
        "modules": ["booking"],
        "report_summary_visibility": "attendees",
    }
    again = await client.get("/tenant", headers=owner(two_tenants, a))
    assert again.json() == response.json()


async def test_only_what_is_sent_changes(client, two_tenants):
    a = two_tenants.a

    response = await client.patch(
        "/tenant", json={"name": "Only name"}, headers=owner(two_tenants, a)
    )

    assert response.json()["name"] == "Only name"
    assert response.json()["timezone"] == "UTC"
    assert response.json()["modules"] == []


async def test_the_slug_cannot_be_changed(client, two_tenants):
    a = two_tenants.a

    response = await client.patch("/tenant", json={"slug": "hacked"}, headers=owner(two_tenants, a))

    assert response.json()["slug"] == "studio-a"


@pytest.mark.parametrize("role", ["coach", "member"])
async def test_only_owners_change_the_studio(client, two_tenants, role):
    a = two_tenants.a

    response = await client.patch(
        "/tenant", json={"name": "x"}, headers=two_tenants.headers(a.users[role], a.id)
    )

    assert (response.status_code, response.json()["detail"]) == (403, "insufficient_role")


async def test_changing_needs_a_login(client):
    assert (await client.patch("/tenant", json={"name": "x"})).status_code in (401, 403)


async def test_one_studio_cannot_change_another(client, two_tenants):
    a, b = two_tenants.a, two_tenants.b

    response = await client.patch(
        "/tenant", json={"name": "x"}, headers=two_tenants.headers(a.users["owner"], b.id)
    )

    assert response.status_code in (403, 404)
    other = await client.get("/tenant", headers=owner(two_tenants, b))
    assert other.json()["name"] == "studio-b"


@pytest.mark.parametrize("name", ["", "   ", "x" * 101, "a\x00b"])
async def test_a_bad_name_is_refused(client, two_tenants, name):
    response = await client.patch(
        "/tenant", json={"name": name}, headers=owner(two_tenants, two_tenants.a)
    )

    assert response.status_code == 422


@pytest.mark.parametrize("zone", ["", "Mars/Olympus", "+02:00", "../etc/passwd", "America", "/UTC"])
async def test_a_timezone_must_be_an_iana_name(client, two_tenants, zone):
    response = await client.patch(
        "/tenant", json={"timezone": zone}, headers=owner(two_tenants, two_tenants.a)
    )

    assert (response.status_code, response.json()["detail"]) == (422, "invalid_timezone")


async def test_an_unknown_module_is_refused(client, two_tenants):
    response = await client.patch(
        "/tenant",
        json={"modules": ["booking", "karaoke"]},
        headers=owner(two_tenants, two_tenants.a),
    )

    assert (response.status_code, response.json()["detail"]) == (422, "unknown_module")


async def test_modules_are_deduplicated(client, two_tenants):
    response = await client.patch(
        "/tenant",
        json={"modules": ["booking", "booking"]},
        headers=owner(two_tenants, two_tenants.a),
    )

    assert response.json()["modules"] == ["booking"]


async def test_booking_can_go_off_when_nothing_uses_it(client, two_tenants, db_session):
    a = two_tenants.a
    await with_booking(db_session, a)
    await booking_class(db_session, a, starts_in=-timedelta(days=2))  # already happened
    await booking_class(db_session, a, status="cancelled")  # will not happen

    response = await client.patch("/tenant", json={"modules": []}, headers=owner(two_tenants, a))

    assert (response.status_code, response.json()["modules"]) == (200, [])


async def test_booking_stays_on_while_a_booking_class_is_coming_up(client, two_tenants, db_session):
    a = two_tenants.a
    await with_booking(db_session, a)
    await booking_class(db_session, a)

    response = await client.patch("/tenant", json={"modules": []}, headers=owner(two_tenants, a))

    assert (response.status_code, response.json()["detail"]) == (409, "booking_in_use")
    assert (await db_session.get(Tenant, a.id)).modules == ["booking"]


async def test_booking_stays_on_while_a_booking_series_runs(client, two_tenants, db_session):
    a = two_tenants.a
    await with_booking(db_session, a)
    ct = await booking_class(db_session, a, starts_in=-timedelta(days=9))
    db_session.add(
        ClassSeries(
            tenant_id=a.id,
            class_type_id=ct.id,
            coach_id=a.users["coach"],
            weekday=0,
            start_time=time(10),
            duration_minutes=60,
            first_date=date(2026, 1, 1),
        )
    )
    await db_session.flush()

    response = await client.patch("/tenant", json={"modules": []}, headers=owner(two_tenants, a))

    assert response.status_code == 409


async def test_another_studios_booking_classes_do_not_block(client, two_tenants, db_session):
    a, b = two_tenants.a, two_tenants.b
    await with_booking(db_session, a)
    await booking_class(db_session, b)

    response = await client.patch("/tenant", json={"modules": []}, headers=owner(two_tenants, a))

    assert response.status_code == 200


async def test_an_owner_opens_and_closes_report_summaries(client, two_tenants):
    a = two_tenants.a
    first = await client.patch(
        "/tenant", json={"report_summary_visibility": "everyone"}, headers=owner(two_tenants, a)
    )
    second = await client.patch(
        "/tenant", json={"report_summary_visibility": "attendees"}, headers=owner(two_tenants, a)
    )

    assert first.json()["report_summary_visibility"] == "everyone"
    assert second.json()["report_summary_visibility"] == "attendees"


async def test_an_unknown_visibility_is_refused(client, two_tenants):
    response = await client.patch(
        "/tenant",
        json={"report_summary_visibility": "public"},
        headers=owner(two_tenants, two_tenants.a),
    )

    assert response.status_code == 422
