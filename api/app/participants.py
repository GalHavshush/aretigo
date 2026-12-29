"""What the studio knows about a participant. Today: the notes coaches wrote about them, inside a
class report (`reports.py`) or on their own, outside any class (here)."""

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, ConfigDict, EmailStr, StrictBool, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance import last_visits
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


class WalkInListed(WalkInOut):
    last_visit: datetime | None  # the start of the latest class they came to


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
    # Who wrote it, by name (never email), so coaches can tell each other's notes apart. A deleted
    # account reads "Deleted user" (deletion overwrites the name).
    author_name: str
    shared_with_member: bool
    created_at: datetime


def _staff_note(note: ParticipantNote, author_name: str) -> StaffNote:
    return StaffNote(
        id=note.id,
        session_id=note.session_id,
        author_id=note.author_id,
        author_name=author_name,
        body=note.body,
        shared_with_member=note.shared_with_member,
        created_at=note.created_at,
    )


class MemberNote(BaseModel):
    """A note as the member it is about sees it. Only shared notes ever reach this model, so it has
    no flag and no author id. The author's name is shown, so every note is signed."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    session_id: uuid.UUID | None
    body: str
    author_name: str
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
    - **Member:** only their own participant, and only the notes a coach shared with them, with the
      author's name but no author id or flag. The filter is in the query, so a private note is never even fetched.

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
        select(ParticipantNote, User.name)
        .join(User, User.id == ParticipantNote.author_id)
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
    rows = (await session.execute(notes)).all()
    if staff:
        return [_staff_note(note, author) for note, author in rows]
    return [
        MemberNote(id=n.id, session_id=n.session_id, body=n.body, author_name=a, created_at=n.created_at)
        for n, a in rows
    ]


NoteBody = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=5000), NoNul
]


class NoteIn(BaseModel):
    body: NoteBody
    # Fails private: a note is staff-only until a coach shares it.
    shared_with_member: StrictBool = False


class NotePatch(BaseModel):
    """Only what is sent changes. `body` cannot be set to null or blank (delete the note instead)."""

    body: NoteBody | None = None
    shared_with_member: StrictBool | None = None


async def _known_participant(
    session: AsyncSession, ctx: TenantContext, participant_id: uuid.UUID
) -> None:
    """404 `participant_not_found` for a missing participant or one of another studio."""
    found = await session.scalar(
        select(Participant.id).where(
            Participant.id == participant_id, Participant.tenant_id == ctx.tenant_id
        )
    )
    if found is None:
        raise HTTPException(status_code=404, detail="participant_not_found")


async def _own_free_note(
    session: AsyncSession, ctx: TenantContext, participant_id: uuid.UUID, note_id: uuid.UUID
) -> ParticipantNote:
    """The note to change, locked, or the refusal. Same 404 for a missing note, one about someone
    else and one of another studio. A note written in a class report is refused (`409`): the
    report's `PUT` is the only thing that writes those. A coach may change only their own notes;
    an owner any."""
    note = await session.scalar(
        select(ParticipantNote)
        .where(
            ParticipantNote.id == note_id,
            ParticipantNote.participant_id == participant_id,
            ParticipantNote.tenant_id == ctx.tenant_id,
        )
        .with_for_update()
    )
    if note is None:
        raise HTTPException(status_code=404, detail="note_not_found")
    if note.session_id is not None:
        raise HTTPException(status_code=409, detail="note_belongs_to_report")
    if ctx.role != "owner" and note.author_id != ctx.user.id:
        raise HTTPException(status_code=403, detail="not_your_note")
    return note


@router.post("/{participant_id}/notes", status_code=201)
async def add_note(
    participant_id: uuid.UUID,
    body: NoteIn,
    ctx: CoachCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> StaffNote:
    """A coach or owner writes a note about a participant outside any class (`session_id` null),
    private unless `shared_with_member` is true. The author is the caller. A participant of
    another studio or a missing one gets `404 participant_not_found`."""
    await _known_participant(session, ctx, participant_id)
    author_name = ctx.user.name  # read before the commit, which expires the user object
    note = ParticipantNote(
        tenant_id=ctx.tenant_id,
        participant_id=participant_id,
        session_id=None,
        author_id=ctx.user.id,
        body=body.body,
        shared_with_member=body.shared_with_member,
    )
    session.add(note)
    await session.commit()
    await session.refresh(note)
    return _staff_note(note, author_name)


@router.patch("/{participant_id}/notes/{note_id}")
async def change_note(
    participant_id: uuid.UUID,
    note_id: uuid.UUID,
    body: NotePatch,
    ctx: CoachCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> StaffNote:
    """Edit the text and/or the share switch of a note written outside a class. A coach may edit
    only their own (`403 not_your_note`), an owner any. `409 note_belongs_to_report` for a note
    written in a class report. A changed note keeps its `created_at`.
    ponytail: the author stays the original writer when an owner edits; no edit history."""
    note = await _own_free_note(session, ctx, participant_id, note_id)
    if body.body is not None:
        note.body = body.body
    if body.shared_with_member is not None:
        note.shared_with_member = body.shared_with_member
    await session.commit()
    await session.refresh(note)
    author = await session.scalar(select(User.name).where(User.id == note.author_id))
    return _staff_note(note, author or "")


@router.delete("/{participant_id}/notes/{note_id}", status_code=204)
async def delete_note(
    participant_id: uuid.UUID,
    note_id: uuid.UUID,
    ctx: CoachCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> Response:
    """Delete a note written outside a class. Same rules as editing one."""
    note = await _own_free_note(session, ctx, participant_id, note_id)
    await session.execute(delete(ParticipantNote).where(ParticipantNote.id == note.id))
    await session.commit()
    return Response(status_code=204)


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
) -> list[WalkInListed]:
    """The studio's people without an account, by name. Coaches and owners; only an owner sees the
    emails. Someone an owner removed (their row is also without an account) is not a walk-in.
    `last_visit` is the start of the latest class they were marked as having come to, or null."""
    visits = last_visits(ctx.tenant_id)
    rows = await session.execute(
        select(Participant, visits.c.last_visit)
        .outerjoin(visits, visits.c.participant_id == Participant.id)
        .where(
            Participant.tenant_id == ctx.tenant_id,
            Participant.user_id.is_(None),
            Participant.removed_at.is_(None),
        )
        .order_by(Participant.name, Participant.id)
    )
    return [
        WalkInListed(
            **walk_in_out(person, show_email=ctx.role == "owner").model_dump(),
            last_visit=last_visit,
        )
        for person, last_visit in rows
    ]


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
