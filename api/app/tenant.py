import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import KNOWN_MODULES, TenantContext, TenantCtx, require_role
from app.models import ClassSeries, ClassSession, ClassType, Tenant
from app.text import NoNul

OwnerCtx = Annotated[TenantContext, Depends(require_role("owner"))]

router = APIRouter(tags=["tenant"])


class TenantDetail(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    timezone: str  # IANA name; times are UTC instants and this is how a client shows them
    modules: list[str]
    # who reads a class report's summary besides staff: only members who attended, or every member
    report_summary_visibility: Literal["attendees", "everyone"]


@router.get("/tenant")
async def get_tenant(
    ctx: TenantCtx, session: Annotated[AsyncSession, Depends(get_session)]
) -> TenantDetail:
    """The studio named by `X-Tenant-Id`, with its timezone and the optional modules it has switched on. Any member.

    Studio-level facts live here and the user's own data lives in `/me`. The studio comes from the
    verified membership, so there is no id in the path to get wrong.
    """
    row = await session.scalar(select(Tenant).where(Tenant.id == ctx.tenant_id))
    return TenantDetail.model_validate(row)


class TenantIn(BaseModel):
    """Every field optional: what is sent changes, what is left out stays."""

    name: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), NoNul
        ]
        | None
    ) = None
    timezone: str | None = None
    modules: list[str] | None = None  # the whole list of modules that should be on
    report_summary_visibility: Literal["attendees", "everyone"] | None = None


def _is_iana(name: str) -> bool:
    try:
        ZoneInfo(name)
    except (KeyError, ValueError, OSError):  # unknown name, "../x", a directory, an empty string
        return False
    return True


async def _booking_in_use(session: AsyncSession, tenant_id: uuid.UUID, timezone: str) -> bool:
    """A scheduled booking-mode class that has not started, or a booking-mode weekly class that
    still generates classes."""
    booking = select(ClassType.id).where(
        ClassType.tenant_id == tenant_id, ClassType.attendance_mode == "booking"
    )
    studio_today = datetime.now(ZoneInfo(timezone)).date()  # series dates are the studio's dates
    upcoming = exists().where(
        ClassSession.tenant_id == tenant_id,
        ClassSession.class_type_id.in_(booking),
        ClassSession.status == "scheduled",
        ClassSession.starts_at > datetime.now(UTC),
    )
    running = exists().where(
        ClassSeries.tenant_id == tenant_id,
        ClassSeries.class_type_id.in_(booking),
        or_(ClassSeries.last_date.is_(None), ClassSeries.last_date >= studio_today),
    )
    return bool(await session.scalar(select(upcoming | running)))


@router.patch("/tenant")
async def update_tenant(
    body: TenantIn, ctx: OwnerCtx, session: Annotated[AsyncSession, Depends(get_session)]
) -> TenantDetail:
    """Change the studio's name, timezone, modules or who reads report summaries. Owner only. Returns the studio as `GET /tenant`.

    The slug never changes. A timezone that is not an IANA name is `422 invalid_timezone`; sessions
    already made keep their UTC instants (only the hour shown changes), and weekly classes made
    from now on follow the new clock. A module that does not exist is `422 unknown_module`.
    Switching `booking` off while booking-mode classes are still coming up is
    `409 booking_in_use`: change those class types to RSVP, or end them, first.
    `report_summary_visibility` is `attendees` (a member reads a class's summary only if they
    attended) or `everyone`; anything else is `422`.
    """
    # The row is locked so two owners saving at once take turns instead of overwriting each other.
    row = await session.scalar(select(Tenant).where(Tenant.id == ctx.tenant_id).with_for_update())
    if body.timezone is not None:
        if not _is_iana(body.timezone):
            raise HTTPException(status_code=422, detail="invalid_timezone")
        row.timezone = body.timezone
    if body.modules is not None:
        if not set(body.modules) <= KNOWN_MODULES:
            raise HTTPException(status_code=422, detail="unknown_module")
        wanted = list(dict.fromkeys(body.modules))  # no duplicates, order kept
        if (
            "booking" in row.modules
            and "booking" not in wanted
            and await _booking_in_use(session, row.id, row.timezone)
        ):
            raise HTTPException(status_code=409, detail="booking_in_use")
        row.modules = wanted
    if body.report_summary_visibility is not None:
        row.report_summary_visibility = body.report_summary_visibility
    if body.name is not None:
        row.name = body.name
    result = TenantDetail.model_validate(row)  # before the commit: commit expires `row`
    await session.commit()
    return result
