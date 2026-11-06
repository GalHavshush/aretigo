"""The people of a studio and their roles (step 52a): who they are, and changing a role.
Removing a member is step 52b."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance import CoachCtx
from app.class_types import OwnerCtx
from app.db import get_session
from app.models import ClassSeries, ClassSession, Membership, Participant, Tenant, User

router = APIRouter(prefix="/members", tags=["members"])


class MemberOut(BaseModel):
    user_id: uuid.UUID
    participant_id: uuid.UUID | None  # what a timeline opens by
    name: str
    role: str
    email: str | None  # owners only: a coach needs a name to find someone, not their address


class RoleIn(BaseModel):
    role: Literal["owner", "coach", "member"]


async def member_rows(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID | None = None
) -> list[tuple]:
    query = (
        select(User.id, Participant.id, User.name, Membership.role, User.email)
        .join(Membership, Membership.user_id == User.id)
        .outerjoin(
            Participant,
            (Participant.user_id == User.id) & (Participant.tenant_id == Membership.tenant_id),
        )
        .where(Membership.tenant_id == tenant_id)
        .order_by(User.name, User.id)  # id: a stable order for equal names
    )
    if user_id is not None:
        query = query.where(User.id == user_id)
    return [tuple(row) for row in await session.execute(query)]


def member_out(row: tuple, show_email: bool) -> MemberOut:
    user_id, participant_id, name, role, email = row
    return MemberOut(
        user_id=user_id,
        participant_id=participant_id,
        name=name,
        role=role,
        email=email if show_email else None,
    )


@router.get("")
async def list_members(
    ctx: CoachCtx, session: Annotated[AsyncSession, Depends(get_session)]
) -> list[MemberOut]:
    """Everyone with a role in the studio named by `X-Tenant-Id`, by name. Coaches and owners
    (a member gets `403 insufficient_role`). Only an owner sees the emails."""
    rows = await member_rows(session, ctx.tenant_id)
    return [member_out(row, show_email=ctx.role == "owner") for row in rows]


async def teaches_upcoming_classes(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> bool:
    """A scheduled class that has not started, or a series that still generates classes."""
    now = datetime.now(UTC)
    timezone = await session.scalar(select(Tenant.timezone).where(Tenant.id == tenant_id))
    studio_today = datetime.now(ZoneInfo(timezone)).date()  # series dates are the studio's dates
    upcoming_session = exists().where(
        ClassSession.tenant_id == tenant_id,
        ClassSession.coach_id == user_id,
        ClassSession.status == "scheduled",
        ClassSession.starts_at > now,
    )
    running_series = exists().where(
        ClassSeries.tenant_id == tenant_id,
        ClassSeries.coach_id == user_id,
        or_(ClassSeries.last_date.is_(None), ClassSeries.last_date >= studio_today),
    )
    return bool(await session.scalar(select(upcoming_session | running_series)))


@router.put("/{user_id}/role")
async def change_role(
    user_id: uuid.UUID,
    body: RoleIn,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> MemberOut:
    """Change someone's role in this studio. Owner only; takes effect on their next request (the
    role is read from the membership every time, so no login needs ending).

    Someone who is not a member of this studio (or does not exist) is `404 member_not_found`.
    The studio's only owner cannot be demoted (`409 last_owner`): make someone else an owner
    first. Taking the coach role from someone who teaches an upcoming class, or a series that
    still generates classes, is `409 coach_has_upcoming_classes`: give those classes to another
    coach first. Setting the role a member already has changes nothing.
    """
    # Lock every owner of the studio before counting them, in id order, so two owners demoting
    # each other at the same moment take turns: the second one sees one owner left and is refused.
    await session.execute(
        select(Membership.id)
        .where(Membership.tenant_id == ctx.tenant_id, Membership.role == "owner")
        .order_by(Membership.id)
        .with_for_update()
    )
    # Then the target (already locked if it is an owner), read after the locks so it is current.
    membership = await session.scalar(
        select(Membership)
        .where(Membership.tenant_id == ctx.tenant_id, Membership.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="member_not_found")

    if membership.role != body.role:
        # Another owner is left? Counted after the locks above, so nobody can change it meanwhile.
        if membership.role == "owner":
            still_owners = await session.scalar(
                select(
                    exists().where(
                        Membership.tenant_id == ctx.tenant_id,
                        Membership.role == "owner",
                        Membership.user_id != user_id,
                    )
                )
            )
            if not still_owners:
                raise HTTPException(status_code=409, detail="last_owner")
        if body.role == "member" and await teaches_upcoming_classes(
            session, ctx.tenant_id, user_id
        ):
            raise HTTPException(status_code=409, detail="coach_has_upcoming_classes")
        membership.role = body.role
        await session.flush()
    (row,) = await member_rows(session, ctx.tenant_id, user_id)
    result = member_out(row, show_email=True)
    await session.commit()
    return result
