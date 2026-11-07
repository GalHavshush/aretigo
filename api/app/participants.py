"""What the studio knows about a participant. Today: the notes coaches wrote about them."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import TenantContext, TenantCtx, is_staff, require_role
from app.models import Group, Participant, ParticipantNote, User
from app.text import NoNul

router = APIRouter(prefix="/participants", tags=["participants"])

CoachCtx = Annotated[TenantContext, Depends(require_role("coach"))]
OwnerCtx = Annotated[TenantContext, Depends(require_role("owner"))]

SearchText = Annotated[str, StringConstraints(strip_whitespace=True, max_length=100), NoNul]


class ParticipantHit(BaseModel):
    """A search result: just enough to pick the person. Never an email."""

    id: uuid.UUID
    name: str
    group_id: uuid.UUID


class WalkInIn(BaseModel):
    name: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), NoNul
    ]
    group_id: uuid.UUID
    email: EmailStr | None = None


class WalkInOut(BaseModel):
    id: uuid.UUID
    name: str
    group_id: uuid.UUID
    email: str | None  # owners only: a coach needs a name to find someone, not their address


class EmailIn(BaseModel):
    email: EmailStr


class GroupChange(BaseModel):
    group_id: uuid.UUID


class ParticipantGroup(BaseModel):
    participant_id: uuid.UUID
    group_id: uuid.UUID


class StaffNote(BaseModel):
    """A note as staff see it: everything, including who wrote it and whether it is shared."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID | None
    author_id: uuid.UUID
    body: str
    shared_with_member: bool
    created_at: datetime


class MemberNote(BaseModel):
    """A note as the member it is about sees it. Only shared notes ever reach this model, so it has
    no flag, and no author: the member needs neither."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID | None
    body: str
    created_at: datetime


@router.get("/{participant_id}/notes")
async def list_notes(
    participant_id: uuid.UUID,
    ctx: TenantCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[StaffNote] | list[MemberNote]:
    """The notes written about a participant, newest first. What you get depends on your role:

    - **Coach or owner:** every note about any participant of the studio (any coach reads all
      notes), with who wrote each and whether it is shared.
    - **Member:** only their own participant, and only the notes a coach shared with them, without
      author or flag. The filter is in the query, so a private note is never even fetched.

    A participant of another studio, a missing one, and (for a member) anyone but themselves all
    get the same `404 participant_not_found`, so ids cannot be probed. A member with nothing shared
    gets `200 []`, which looks the same as having no notes at all.
    ponytail: no pagination yet; the timeline (step 32) brings cursor pagination.
    """
    staff = is_staff(ctx)
    known = select(Participant.id).where(
        Participant.id == participant_id, Participant.tenant_id == ctx.tenant_id
    )
    notes = (
        select(ParticipantNote)
        .where(
            ParticipantNote.participant_id == participant_id,
            ParticipantNote.tenant_id == ctx.tenant_id,
        )
        .order_by(ParticipantNote.created_at.desc(), ParticipantNote.id)
    )
    if not staff:
        known = known.where(Participant.user_id == ctx.user.id)  # only about themselves
        notes = notes.where(ParticipantNote.shared_with_member.is_(True))  # only what was shared
    if await session.scalar(known) is None:
        raise HTTPException(status_code=404, detail="participant_not_found")
    rows = await session.scalars(notes)
    if staff:
        return [StaffNote.model_validate(row) for row in rows]
    return [MemberNote.model_validate(row) for row in rows]


@router.get("")
async def search_participants(
    ctx: CoachCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
    q: SearchText = "",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> list[ParticipantHit]:
    """Search the studio's participants by name, for coaches and owners (a member gets
    `403 insufficient_role`).

    `q` matches anywhere in the name, ignoring letter case; `%` and `_` in it are ordinary
    characters, not wildcards. An empty `q` lists the first names alphabetically, so a picker has
    something to show. At most `limit` results (default 20, at most 50): narrow `q` to find
    someone else, there is no next page. Only this studio's participants, by name and never email.
    A deleted account (its participant is renamed "Deleted user") is left out, and so is someone
    an owner removed from the studio (step 52b); a participant without an account (a kid,
    step 47) is kept.
    """
    hits = (
        select(Participant.id, Participant.name, Participant.group_id)
        # Outer join: someone without an account has no user row, so `deleted_at` is NULL and they stay.
        .outerjoin(User, User.id == Participant.user_id)
        .where(
            Participant.tenant_id == ctx.tenant_id,
            User.deleted_at.is_(None),
            Participant.removed_at.is_(None),
        )
        .order_by(Participant.name, Participant.id)
        .limit(limit)
    )
    if q:
        hits = hits.where(Participant.name.icontains(q, autoescape=True))
    return [
        ParticipantHit(id=r.id, name=r.name, group_id=r.group_id)
        for r in await session.execute(hits)
    ]


def walk_in_out(person: Participant, show_email: bool) -> WalkInOut:
    return WalkInOut(
        id=person.id,
        name=person.name,
        group_id=person.group_id,
        email=person.email if show_email else None,
    )


@router.post("", status_code=201)
async def add_walk_in(
    body: WalkInIn,
    ctx: CoachCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> WalkInOut:
    """Add someone who has no account yet (a trial visitor, a drop-in, a member who never installs
    the app), so their attendance and notes can be recorded. Coaches and owners. The email is
    optional; it is where an owner can invite them later. A group of another studio is
    `422 invalid_group`. Several people may share a name: nothing is checked."""
    group = await session.scalar(
        select(Group.id).where(Group.id == body.group_id, Group.tenant_id == ctx.tenant_id)
    )
    if group is None:
        raise HTTPException(status_code=422, detail="invalid_group")
    person = Participant(
        tenant_id=ctx.tenant_id,
        name=body.name,
        group_id=group,
        email=body.email.lower() if body.email else None,
    )
    session.add(person)
    await session.flush()
    result = walk_in_out(person, show_email=ctx.role == "owner")
    await session.commit()
    return result


@router.get("/walk-ins")
async def list_walk_ins(
    ctx: CoachCtx, session: Annotated[AsyncSession, Depends(get_session)]
) -> list[WalkInOut]:
    """The studio's people without an account, by name. Coaches and owners; only an owner sees the
    emails. Someone an owner removed (their row is also without an account) is not a walk-in."""
    rows = await session.scalars(
        select(Participant)
        .where(
            Participant.tenant_id == ctx.tenant_id,
            Participant.user_id.is_(None),
            Participant.removed_at.is_(None),
        )
        .order_by(Participant.name, Participant.id)
    )
    return [walk_in_out(row, show_email=ctx.role == "owner") for row in rows]


@router.put("/{participant_id}/email")
async def set_walk_in_email(
    participant_id: uuid.UUID,
    body: EmailIn,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> WalkInOut:
    """Fill in or change a walk-in's email, so the owner can invite them. Owner only. Only a
    walk-in has one: anyone else (an account, a removed person, another studio's participant,
    a missing id) is the same `404 participant_not_found`."""
    person = await session.scalar(
        select(Participant).where(
            Participant.id == participant_id,
            Participant.tenant_id == ctx.tenant_id,
            Participant.user_id.is_(None),
            Participant.removed_at.is_(None),
        )
    )
    if person is None:
        raise HTTPException(status_code=404, detail="participant_not_found")
    person.email = body.email.lower()
    result = walk_in_out(person, show_email=True)
    await session.commit()
    return result


@router.put("/{participant_id}/group")
async def set_group(
    participant_id: uuid.UUID,
    body: GroupChange,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ParticipantGroup:
    """Move a participant into another group of the studio (a teen becomes an adult). Owner only;
    putting someone in the group they are already in is fine (200).

    A participant or a group of another studio gets the same `404 participant_not_found` or
    `404 group_not_found` as a missing one, so ids cannot be probed. If the group is deleted at the
    very moment of the move, the same-studio key refuses the write and the answer is the same
    `404 group_not_found`.
    """
    person = await session.scalar(
        select(Participant).where(
            Participant.id == participant_id, Participant.tenant_id == ctx.tenant_id
        )
    )
    if person is None:
        raise HTTPException(status_code=404, detail="participant_not_found")
    group = await session.scalar(
        select(Group.id).where(Group.id == body.group_id, Group.tenant_id == ctx.tenant_id)
    )
    if group is None:
        raise HTTPException(status_code=404, detail="group_not_found")
    try:
        # A savepoint, so a refused write leaves the session usable.
        async with session.begin_nested():
            person.group_id = group
    except IntegrityError as error:
        if "fk_participants_group_same_tenant" not in str(error.orig):
            raise
        raise HTTPException(status_code=404, detail="group_not_found")
    result = ParticipantGroup(participant_id=person.id, group_id=person.group_id)
    await session.commit()
    return result
