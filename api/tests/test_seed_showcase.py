from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.models import ClassSession, Tenant, User
from scripts.seed_showcase import EN, HE, main, seed_studio

# The logins we hand out, and the ones `DEMO_ACCOUNTS` protects in the hosted demo.
HANDED_OUT = {
    "larkspur-owner",
    "priya@larkspur.example",
    "marcus@larkspur.example",
    "tom@larkspur.example",
    "maya.marsh@example.com",
    "galim-owner",
    "michal@galim.example.org",
    "yoav@galim.example.org",
    "daniel@galim.example.org",
    "hila.cohen@example.org",
}


@pytest.mark.parametrize(
    "url",
    [
        "",
        "postgresql+asyncpg://u:p@host/postgres",
        "postgresql+asyncpg://u:p@host/aretigo_showcase_2",
        "postgresql+asyncpg://u:p@host/postgres?options=aretigo_showcase",
    ],
)
async def test_any_other_database_is_refused_before_connecting(monkeypatch, url):
    monkeypatch.setenv("DATABASE_URL", url)

    with pytest.raises(SystemExit, match="Refusing to run"):
        await main()


async def test_both_studios_are_filled_with_past_and_coming_classes(db_session):
    now = datetime.now(UTC)
    for lang, data in (("en", EN), ("he", HE)):
        tenant, _, _ = await seed_studio(db_session, lang, data, 60, "not-a-real-hash")

        async def count(*where, tenant_id=tenant.id):
            return await db_session.scalar(
                select(func.count())
                .select_from(ClassSession)
                .where(ClassSession.tenant_id == tenant_id, *where)
            )

        assert await count(ClassSession.starts_at < now) > 50
        assert await count(ClassSession.starts_at > now) > 50
        # Without its slot, extending a weekly class would add a second one next to a moved one.
        assert await count(ClassSession.series_slot.is_distinct_from(ClassSession.starts_at)) == 0

    assert await db_session.scalar(select(func.count()).select_from(Tenant)) == 2
    assert HANDED_OUT <= set(await db_session.scalars(select(User.email)))
