import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, StringConstraints
from sqlalchemy import delete, func, select, true, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import TenantContext, TenantCtx, require_role, studio_has_module
from app.models import ClassType, ClassTypeGroup, Group
from app.text import NoNul

router = APIRouter(prefix="/class-types", tags=["class types"])

# Only owners change class types; anyone in the studio can read them.
OwnerCtx = Annotated[TenantContext, Depends(require_role("owner"))]

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), NoNul]
Description = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000), NoNul]


Colour = Literal["orange", "peach", "blue", "green", "purple", "grey"]


class ClassTypeIn(BaseModel):
    name: Name
    # Omitted: `rsvp` when creating, unchanged when updating.
    attendance_mode: Literal["rsvp", "booking"] | None = None
    # Omitted: `orange` when creating, unchanged when updating.
    colour: Colour | None = None
    # Omitted: none when creating, unchanged when updating; empty text clears it.
    description: Description | None = None
    # The groups the class type is for. Omitted: none (everyone) when creating, unchanged when
    # updating; a list sets exactly those groups; an empty list means everyone.
    group_ids: list[uuid.UUID] | None = None


class ClassTypeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    attendance_mode: str
    colour: str
    description: str | None
    archived_at: datetime | None
    # Sorted by group name. Empty means everyone.
    group_ids: list[uuid.UUID]


def _out(row: ClassType, group_ids: list[uuid.UUID]) -> ClassTypeOut:
    return ClassTypeOut(
        id=row.id,
        name=row.name,
        attendance_mode=row.attendance_mode,
        colour=row.colour,
        description=row.description,
        archived_at=row.archived_at,
        group_ids=group_ids,
    )


async def _groups_of(
    session: AsyncSession, class_type_ids: list[uuid.UUID]
) -> dict[uuid.UUID, list[uuid.UUID]]:
    """The group ids of each class type, sorted by group name, in one query. A class type with no
    groups is not in the result."""
    found: dict[uuid.UUID, list[uuid.UUID]] = {}
    rows = await session.execute(
        select(ClassTypeGroup.class_type_id, ClassTypeGroup.group_id)
        .join(Group, Group.id == ClassTypeGroup.group_id)
        .where(ClassTypeGroup.class_type_id.in_(class_type_ids))
        .order_by(func.lower(Group.name), Group.id)
    )
    for class_type_id, group_id in rows:
        found.setdefault(class_type_id, []).append(group_id)
    return found


async def _check_groups(
    session: AsyncSession, ctx: TenantContext, group_ids: list[uuid.UUID]
) -> set[uuid.UUID]:
    """The ids as a set (repeats count once), every one a group of this studio (`422
    invalid_group` otherwise). Called before anything is written, so a refusal leaves nothing."""
    wanted = set(group_ids)
    if wanted:
        known = await session.scalar(
            select(func.count())
            .select_from(Group)
            .where(Group.tenant_id == ctx.tenant_id, Group.id.in_(wanted))
        )
        if known != len(wanted):
            raise HTTPException(status_code=422, detail="invalid_group")
    return wanted


async def _set_groups(
    session: AsyncSession, ctx: TenantContext, class_type_id: uuid.UUID, wanted: set[uuid.UUID]
) -> None:
    """Make `wanted` (already checked) exactly the groups of the class type. If a group is deleted
    at the very moment of the write, the same-studio key refuses it: the same `422 invalid_group`."""
    try:
        async with (
            session.begin_nested()
        ):  # a savepoint, so a refused write leaves the session usable
            await session.execute(
                delete(ClassTypeGroup).where(ClassTypeGroup.class_type_id == class_type_id)
            )
            session.add_all(
                ClassTypeGroup(tenant_id=ctx.tenant_id, class_type_id=class_type_id, group_id=g)
                for g in wanted
            )
    except IntegrityError as error:
        if "fk_class_type_groups_group_same_tenant" not in str(error.orig):
            raise
        raise HTTPException(status_code=422, detail="invalid_group")


async def _require_booking_module(
    session: AsyncSession, ctx: TenantContext, new_mode: str | None, current_mode: str
) -> None:
    """Switching a class type TO `booking` needs the studio's booking module (403 `module_disabled`).

    Only a change is checked: renaming a booking type or sending `booking` again is fine even if
    the module was switched off since, and going back to `rsvp` is always allowed.
    """
    if (
        new_mode == "booking"
        and current_mode != "booking"
        and not await studio_has_module(session, ctx.tenant_id, "booking")
    ):
        raise HTTPException(status_code=403, detail="module_disabled")


async def _require_free_name(
    session: AsyncSession, ctx: TenantContext, name: str, own_id: uuid.UUID | None = None
) -> None:
    """A name another class type of the studio has (any letter case, archived or not) is a 409.

    The common case, answered before anything is written. The unique index is what really
    guarantees it: see `_flush_or_name_taken` for two requests that pass this check together.
    """
    taken = await session.scalar(
        select(ClassType.id).where(
            ClassType.tenant_id == ctx.tenant_id,
            func.lower(ClassType.name) == name.lower(),
            ClassType.id != own_id if own_id else true(),
        )
    )
    if taken is not None:
        raise HTTPException(status_code=409, detail="class_type_name_taken")


async def _flush_or_name_taken(session: AsyncSession) -> None:
    """Write pending changes; if the unique index refuses the name (a simultaneous request got
    there between `_require_free_name` and now) it is the same 409."""
    try:
        await session.flush()
    except IntegrityError as error:
        if "uq_class_types_tenant_id_lower_name" not in str(error.orig):
            raise
        raise HTTPException(status_code=409, detail="class_type_name_taken")


@router.get("")
async def list_class_types(
    ctx: TenantCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
    include_archived: bool = False,
) -> list[ClassTypeOut]:
    """The class types of the studio named by `X-Tenant-Id`, ordered by name. Any member.

    Archived ones are hidden unless `?include_archived=true`.
    """
    query = select(ClassType).where(ClassType.tenant_id == ctx.tenant_id)
    if not include_archived:
        query = query.where(ClassType.archived_at.is_(None))
    rows = await session.scalars(query.order_by(ClassType.name))
    rows = list(rows)
    groups = await _groups_of(session, [row.id for row in rows])
    return [_out(row, groups.get(row.id, [])) for row in rows]


@router.post("", status_code=201)
async def create_class_type(
    body: ClassTypeIn, ctx: OwnerCtx, session: Annotated[AsyncSession, Depends(get_session)]
) -> ClassTypeOut:
    """Create a class type in the studio named by `X-Tenant-Id`. Owner only.

    The studio comes from the verified header, never from the body. `attendance_mode` defaults to
    `rsvp` `colour` to `orange`, `description` to none and `group_ids` to none (a class type for everyone; a group of another studio is `422 invalid_group`); `booking` needs the studio's booking module (`403 module_disabled`). A name the studio
    already has, in any letter case and even on an archived type, is `409 class_type_name_taken`.
    """
    await _require_booking_module(session, ctx, body.attendance_mode, current_mode="rsvp")
    await _require_free_name(session, ctx, body.name)
    wanted = await _check_groups(session, ctx, body.group_ids or [])
    row = ClassType(
        tenant_id=ctx.tenant_id,
        name=body.name,
        attendance_mode=body.attendance_mode or "rsvp",
        colour=body.colour or "orange",
        description=body.description or None,
    )
    session.add(row)
    await _flush_or_name_taken(session)  # also assigns the id
    if wanted:
        await _set_groups(session, ctx, row.id, wanted)
    created = _out(row, (await _groups_of(session, [row.id])).get(row.id, []))
    await session.commit()  # after reading `created`: a commit expires `row`
    return created


@router.put("/{class_type_id}")
async def update_class_type(
    class_type_id: uuid.UUID,
    body: ClassTypeIn,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClassTypeOut:
    """Rename a class type of this studio, and optionally change its attendance mode, colour or description. Owner only.

    An omitted `attendance_mode` leaves the mode as it is; switching to `booking` needs the booking
    module (`403 module_disabled`). A name another class type of the studio has is
    `409 class_type_name_taken` (renaming to its own name, or only changing its case, is fine).

    A class type of another studio gets the same `404 class_type_not_found` as one that does not
    exist, so ids cannot be probed.
    """
    row = await session.scalar(
        select(ClassType).where(ClassType.id == class_type_id, ClassType.tenant_id == ctx.tenant_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="class_type_not_found")
    await _require_booking_module(session, ctx, body.attendance_mode, row.attendance_mode)
    await _require_free_name(session, ctx, body.name, own_id=row.id)
    wanted = None if body.group_ids is None else await _check_groups(session, ctx, body.group_ids)
    row.name = body.name
    if body.attendance_mode is not None:
        row.attendance_mode = body.attendance_mode
    if body.colour is not None:
        row.colour = body.colour
    if body.description is not None:
        row.description = body.description or None
    await _flush_or_name_taken(session)
    if wanted is not None:
        await _set_groups(session, ctx, row.id, wanted)
    renamed = _out(row, (await _groups_of(session, [row.id])).get(row.id, []))
    await session.commit()
    return renamed


async def _set_archived(
    class_type_id: uuid.UUID, ctx: TenantContext, session: AsyncSession, archived: bool
) -> ClassTypeOut:
    """Archive or unarchive a class type of this studio, and return it.

    The guarded UPDATE only touches a row that is not already in the target state, so repeating a
    request changes nothing and an archived type keeps its first `archived_at`.
    """
    row = await session.scalar(
        select(ClassType).where(ClassType.id == class_type_id, ClassType.tenant_id == ctx.tenant_id)
    )
    if row is None:
        raise HTTPException(status_code=404, detail="class_type_not_found")
    await session.execute(
        update(ClassType)
        .where(
            ClassType.id == class_type_id,
            ClassType.archived_at.is_(None) if archived else ClassType.archived_at.is_not(None),
        )
        .values(archived_at=datetime.now(UTC) if archived else None)
    )
    await session.refresh(row)  # the UPDATE bypassed the loaded object
    result = _out(row, (await _groups_of(session, [row.id])).get(row.id, []))
    await session.commit()
    return result


@router.post("/{class_type_id}/archive")
async def archive_class_type(
    class_type_id: uuid.UUID,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClassTypeOut:
    """Hide a class type and stop new sessions from using it. Owner only; repeating is fine (200).

    Existing sessions, reports and notes are untouched. Another studio's class type gets the same
    `404 class_type_not_found` as a missing one.
    """
    return await _set_archived(class_type_id, ctx, session, archived=True)


@router.post("/{class_type_id}/unarchive")
async def unarchive_class_type(
    class_type_id: uuid.UUID,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ClassTypeOut:
    """Make an archived class type active again. Owner only; repeating is fine (200)."""
    return await _set_archived(class_type_id, ctx, session, archived=False)
