"""Numbers per class for coaches and owners: how many planned to come, and how many actually did.
Whether someone came is recorded per person (`attendance.py`); this file only counts, so a screen
can show a week of classes with one request instead of one request per class."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.models import ClassSession, Rsvp
from app.sessions import CoachCtx, check_range

router = APIRouter(prefix="/attendance-counts", tags=["attendance"])


class ClassCounts(BaseModel):
    session_id: uuid.UUID
    starts_at: datetime
    # The plan (what people said they would do).
    going: int
    maybe: int
    waitlist: int
    # What happened. `not_marked` is people who planned to go and nobody has marked yet: they are
    # not "didn't show" until a coach or the person says so.
    came: int
    didnt_show: int
    not_marked: int


@router.get("")
async def attendance_counts(
    ctx: CoachCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
    from_: Annotated[AwareDatetime, Query(alias="from")],
    to: AwareDatetime,
) -> list[ClassCounts]:
    """One row per class starting in `[from, to)`, earliest first, with the counts above. A coach
    gets their own classes, an owner every class of the studio; a member gets `403
    insufficient_role`. Cancelled classes are left out. A class nobody booked still has a row, with
    zeros. The range follows the schedule's rules: `from` included, `to` not, at most 62 days
    (`422 invalid_range`, `422 range_too_long`).

    `came` is people marked as attended, `didnt_show` people marked as not attended (never someone
    nobody marked), `not_marked` people with the plan "going" and no mark. All of it is one grouped
    query: a class's people are counted with `FILTER`, so the cost does not grow with the number of
    classes.
    """
    check_range(from_, to)
    going = Rsvp.status == "going"
    query = (
        select(
            ClassSession.id,
            ClassSession.starts_at,
            func.count().filter(going),
            func.count().filter(Rsvp.status == "maybe"),
            func.count().filter(Rsvp.status == "waitlist"),
            func.count().filter(Rsvp.attended.is_(True)),
            func.count().filter(Rsvp.attended.is_(False)),
            func.count().filter(going & Rsvp.attended.is_(None)),
        )
        .outerjoin(Rsvp, Rsvp.session_id == ClassSession.id)
        .where(
            ClassSession.tenant_id == ctx.tenant_id,
            ClassSession.status != "cancelled",
            ClassSession.starts_at >= from_,
            ClassSession.starts_at < to,
        )
        .group_by(ClassSession.id, ClassSession.starts_at)
        .order_by(ClassSession.starts_at, ClassSession.id)
    )
    if ctx.role == "coach":  # the same rule as the report queue; an owner sees every class
        query = query.where(ClassSession.coach_id == ctx.user.id)
    rows = await session.execute(query)
    return [ClassCounts(**dict(zip(ClassCounts.model_fields, r, strict=True))) for r in rows]
