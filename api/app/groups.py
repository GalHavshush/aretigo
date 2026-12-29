import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import func, select, true
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import TenantContext, TenantCtx, require_role
from app.models import Group, Tenant
from app.text import NoNul

router = APIRouter(prefix="/groups", tags=["groups"])

# Only owners change groups; anyone in the studio can read them (the app shows them as tags).
OwnerCtx = Annotated[TenantContext, Depends(require_role("owner"))]

# The group every studio starts with, in the studio's language (step 72).
STARTER_GROUPS = {"en": "Adults", "he": "מבוגרים"}

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), NoNul]


class GroupIn(BaseModel):
    name: Name


class GroupOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str


async def _require_free_name(
    session: AsyncSession, ctx: TenantContext, name: str, own_id: uuid.UUID | None = None
) -> None:
    """A name another group of the studio has (any letter case) is a 409, answered before anything
    is written. The unique index guarantees it; see `_flush_or_name_taken`."""
    taken = await session.scalar(
        select(Group.id).where(
            Group.tenant_id == ctx.tenant_id,
            func.lower(Group.name) == name.lower(),
            Group.id != own_id if own_id else true(),
        )
    )
    if taken is not None:
        raise HTTPException(status_code=409, detail="group_name_taken")


async def _flush_or_name_taken(session: AsyncSession) -> None:
    """Write pending changes; if the unique index refuses the name (a simultaneous request got
    there between `_require_free_name` and now) it is the same 409."""
    try:
        await session.flush()
    except IntegrityError as error:
        if "uq_groups_tenant_id_lower_name" not in str(error.orig):
            raise
        raise HTTPException(status_code=409, detail="group_name_taken")


async def _own_group(session: AsyncSession, ctx: TenantContext, group_id: uuid.UUID) -> Group:
    """The group of this studio, or `404 group_not_found`: another studio's group looks exactly like
    a missing one, so ids cannot be probed."""
    row = await session.scalar(
        select(Group).where(Group.id == group_id, Group.tenant_id == ctx.tenant_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="group_not_found")
    return row


@router.get("")
async def list_groups(
    ctx: TenantCtx, session: Annotated[AsyncSession, Depends(get_session)]
) -> list[GroupOut]:
    """The groups of the studio named by `X-Tenant-Id`, ordered by name. Any member."""
    rows = await session.scalars(
        select(Group).where(Group.tenant_id == ctx.tenant_id).order_by(Group.name)
    )
    return [GroupOut.model_validate(row) for row in rows]


@router.post("", status_code=201)
async def create_group(
    body: GroupIn, ctx: OwnerCtx, session: Annotated[AsyncSession, Depends(get_session)]
) -> GroupOut:
    """Create a group in the studio named by `X-Tenant-Id`. Owner only. The studio comes from the
    verified header, never from the body. A name the studio already has, in any letter case, is
    `409 group_name_taken`."""
    await _require_free_name(session, ctx, body.name)
    row = Group(tenant_id=ctx.tenant_id, name=body.name)
    session.add(row)
    await _flush_or_name_taken(session)  # also assigns the id
    created = GroupOut.model_validate(row)  # read before commit, which expires `row`
    await session.commit()
    return created


@router.put("/{group_id}")
async def rename_group(
    group_id: uuid.UUID,
    body: GroupIn,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> GroupOut:
    """Rename a group of this studio. Owner only. A name another group has is `409
    group_name_taken` (renaming to its own name, or only changing its case, is fine)."""
    row = await _own_group(session, ctx, group_id)
    await _require_free_name(session, ctx, body.name, own_id=row.id)
    row.name = body.name
    await _flush_or_name_taken(session)
    renamed = GroupOut.model_validate(row)
    await session.commit()
    return renamed


@router.delete("/{group_id}", status_code=204)
async def delete_group(
    group_id: uuid.UUID,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """Delete a group of this studio. Owner only. A studio always keeps one group, because every
    person needs one: deleting the last is `409 last_group`.

    The studio's row is locked first, so two owners deleting two different groups at the same
    moment cannot both see "another one is left" and leave the studio with none. A group that
    people belong to, or that a class type is for, is `409 group_in_use` (the foreign keys refuse,
    so it also holds if someone is moved into it at the same moment).
    """
    await session.execute(select(Tenant.id).where(Tenant.id == ctx.tenant_id).with_for_update())
    row = await _own_group(session, ctx, group_id)
    kept = await session.scalar(
        select(func.count()).select_from(Group).where(Group.tenant_id == ctx.tenant_id)
    )
    if kept <= 1:
        raise HTTPException(status_code=409, detail="last_group")
    try:
        # A savepoint, so a refused delete leaves the session usable.
        async with session.begin_nested():
            await session.delete(row)
    except IntegrityError as error:
        # Someone belongs to it or a class type is for it: the same-studio keys refuse.
        refused = ("fk_participants_group_same_tenant", "fk_class_type_groups_group_same_tenant")
        if not any(name in str(error.orig) for name in refused):
            raise
        raise HTTPException(status_code=409, detail="group_in_use")
    await session.commit()
