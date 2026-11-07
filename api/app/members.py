"""The people of a studio and their roles: who they are, changing a role (step 52a), removing
someone (step 52b) and leaving (step 56)."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import exists, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance import CoachCtx
from app.class_types import OwnerCtx
from app.db import get_session
from app.deletion import erase_from_studio
from app.deps import TenantCtx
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


async def lock_owners(session: AsyncSession, tenant_id: uuid.UUID) -> None:
    """Lock every owner membership of the studio, in id order, before anything counts owners: two
    owners changing each other at the same moment then take turns, and the second one counts
    again after the first has committed."""
    await session.execute(
        select(Membership.id)
        .where(Membership.tenant_id == tenant_id, Membership.role == "owner")
        .order_by(Membership.id)
        .with_for_update()
    )


async def locked_membership(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> Membership:
    """The target's membership, read after the owner locks so it is current; or `404`. Someone
    who is not a member of this studio (or does not exist) is one and the same answer."""
    membership = await session.scalar(
        select(Membership)
        .where(Membership.tenant_id == tenant_id, Membership.user_id == user_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if membership is None:
        raise HTTPException(status_code=404, detail="member_not_found")
    return membership


async def refuse_if_last_owner(
    session: AsyncSession, membership: Membership, tenant_id: uuid.UUID
) -> None:
    """`409 last_owner` when the target is an owner and nobody else is. Counted after the owner
    locks, so nobody can change it meanwhile."""
    if membership.role != "owner":
        return
    other_owner = await session.scalar(
        select(
            exists().where(
                Membership.tenant_id == tenant_id,
                Membership.role == "owner",
                Membership.user_id != membership.user_id,
            )
        )
    )
    if not other_owner:
        raise HTTPException(status_code=409, detail="last_owner")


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
    await lock_owners(session, ctx.tenant_id)
    membership = await locked_membership(session, ctx.tenant_id, user_id)

    if membership.role != body.role:
        await refuse_if_last_owner(session, membership, ctx.tenant_id)  # a no-op unless demoting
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


async def erase_member(session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID) -> None:
    """The rules and the clean-up shared by removing someone and leaving, in the caller's
    transaction (the caller commits)."""
    await lock_owners(session, tenant_id)
    membership = await locked_membership(session, tenant_id, user_id)
    await refuse_if_last_owner(session, membership, tenant_id)
    if await teaches_upcoming_classes(session, tenant_id, user_id):
        raise HTTPException(status_code=409, detail="coach_has_upcoming_classes")
    await erase_from_studio(session, tenant_id, user_id)


# Declared before `/{user_id}` so that "me" is never read as an id.
@router.delete("/me", status_code=204)
async def leave_studio(
    ctx: TenantCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """Leave this studio. Any member, coach or owner. You are treated as a deleted user here and
    nowhere else, exactly as when an owner removes you: the coaching notes about you are erased,
    your upcoming bookings cancelled (the waitlist moves up), your participant is renamed "Deleted
    user" and detached from your account (past attendance and class reports stay, anonymously) and
    your membership goes. Your account and your other studios are untouched.

    The only owner cannot leave (`409 last_owner`): make someone else an owner first. A coach with
    an upcoming class or a running series is `409 coach_has_upcoming_classes`: give those classes
    to another coach first.
    """
    await erase_member(session, ctx.tenant_id, ctx.user.id)
    await session.commit()
    return Response(status_code=204)


@router.delete("/{user_id}", status_code=204)
async def remove_member(
    user_id: uuid.UUID,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """Remove someone from this studio. Owner only. They are treated as a deleted user here and
    nowhere else: the coaching notes about them are erased, their upcoming bookings cancelled (the
    waitlist moves up), their participant is renamed "Deleted user" and detached from the account
    (past attendance and class reports stay, anonymously) and their membership goes. Their account
    and their other studios are untouched. A new invite later starts them as a new participant.

    Someone who is not a member of this studio is `404 member_not_found`. You cannot remove
    yourself (`409 cannot_remove_yourself`). The only owner cannot be removed (`409 last_owner`),
    which only comes up when two owners remove each other at the same moment. A coach with an
    upcoming class or a running series is `409 coach_has_upcoming_classes`.
    """
    if user_id == ctx.user.id:
        raise HTTPException(status_code=409, detail="cannot_remove_yourself")
    await erase_member(session, ctx.tenant_id, user_id)
    await session.commit()
    return Response(status_code=204)
