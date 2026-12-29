"""Deleting an account: what is erased, what is kept, and in which order (step 32b).

The policy lives here, in one place, so a change of advice (what to keep about a deleted member)
is a change to this file only.

- **Anonymized in place, not deleted:** the `users` row stays with its id, so every record that
  points at it keeps working (sessions they taught, reports and notes they wrote, RSVPs), and shows
  a non-identifying author. Email, name and password are overwritten.
- **Erased:** every token (so nobody stays logged in), their push tokens, their memberships, the notes written ABOUT
  them (coaching content about a person), and their bookings and waitlist places for classes that
  have not started (so a dead account cannot hold a seat).
- **Their email address, everywhere it is stored** (step 84): their email changes, every invite to
  it (one still waiting stops working), the failed logins with it, and the email of a walk-in that
  has the same address (the walk-in itself is the studio's record and stays).
- **Kept, anonymously:** their participant rows (renamed), their past RSVPs and attendance, and the
  class-level reports. These are the studio's own history of its classes.
- **Refused:** the only owner of a studio that still has other members, and a coach with an
  upcoming class or a running series in any studio (hand those over first).
"""

import uuid
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import delete, exists, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.auth import lock_user, revoke_all_families
from app.bookings import booking_applies, promote_waitlist
from app.models import (
    ClassSeries,
    ClassSession,
    ClassType,
    EmailChange,
    Invite,
    LoginAttempt,
    Membership,
    Participant,
    ParticipantNote,
    PushOutbox,
    PushToken,
    Rsvp,
    Tenant,
    User,
)

DELETED_NAME = "Deleted user"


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


async def _refuse_if_last_owner(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Deleting the only owner of a studio that still has other members would leave it without
    anyone in charge. They must hand over ownership first (`409 transfer_ownership_first`)."""
    other_owner, other_member = aliased(Membership), aliased(Membership)
    stranded = await session.scalar(
        select(Membership.tenant_id)
        .where(
            Membership.user_id == user_id,
            Membership.role == "owner",
            ~exists().where(
                other_owner.tenant_id == Membership.tenant_id,
                other_owner.role == "owner",
                other_owner.user_id != user_id,
            ),
            exists().where(
                other_member.tenant_id == Membership.tenant_id, other_member.user_id != user_id
            ),
        )
        .limit(1)
    )
    if stranded is not None:
        raise HTTPException(status_code=409, detail="transfer_ownership_first")


async def _refuse_if_teaching(session: AsyncSession, user_id: uuid.UUID) -> None:
    """A coach with an upcoming class or a running series, in any studio, hands those over first
    (`409 coach_has_upcoming_classes`), as when leaving or being removed from one studio."""
    studios = await session.scalars(
        select(Membership.tenant_id).where(Membership.user_id == user_id)
    )
    for tenant_id in studios.all():
        if await teaches_upcoming_classes(session, tenant_id, user_id):
            raise HTTPException(status_code=409, detail="coach_has_upcoming_classes")


async def leave_upcoming_classes(
    session: AsyncSession,
    user_id: uuid.UUID,
    now: datetime,
    tenant_id: uuid.UUID | None = None,
) -> None:
    """Remove the user's bookings and waitlist places for classes that have not started, and let
    the waitlist in where they held a seat. Past classes keep their rows (the studio's history).
    With `tenant_id`, only that studio's classes (removal from one studio, step 52b).

    Each affected session is locked first, in id order, like every other change to a session's
    bookings (step 27); the user lock is always taken before any session lock, and nothing takes
    them the other way round, so these cannot deadlock.
    """
    mine = select(Participant.id).where(Participant.user_id == user_id)
    in_studio = [ClassSession.tenant_id == tenant_id] if tenant_id is not None else []
    upcoming = await session.execute(
        select(
            ClassSession.id,
            ClassSession.tenant_id,
            ClassSession.capacity,
            ClassType.attendance_mode,
        )
        .join(ClassType, ClassType.id == ClassSession.class_type_id)
        .where(
            ClassSession.starts_at > now,
            *in_studio,
            ClassSession.id.in_(select(Rsvp.session_id).where(Rsvp.participant_id.in_(mine))),
        )
        .order_by(ClassSession.id)
        .with_for_update(of=ClassSession, key_share=True)
    )
    for row in upcoming.all():
        removed = await session.scalars(
            delete(Rsvp)
            .where(Rsvp.session_id == row.id, Rsvp.participant_id.in_(mine))
            .returning(Rsvp.status)
        )
        held_a_seat = "going" in list(removed)
        if held_a_seat and await booking_applies(session, row.tenant_id, row.attendance_mode):
            await promote_waitlist(session, row.id, row.capacity)


async def delete_account(session: AsyncSession, user: User) -> None:
    """Delete the account: everything below happens in the caller's transaction, which the caller
    commits last, so it is all or nothing. Takes the per-user lock (13d) before it touches a token,
    so a refresh in flight cannot create one that survives."""
    now = datetime.now(UTC)
    # Before the user lock: confirming an email change and accepting an invite lock their link first,
    # so the same order here means they take turns with this instead of deadlocking. A change that was
    # confirmed while we waited has replaced the address, so read it again.
    await session.execute(delete(EmailChange).where(EmailChange.user_id == user.id))
    await session.refresh(user, ["email"])
    await session.execute(delete(Invite).where(Invite.email == user.email))
    await lock_user(session, user.id)
    await _refuse_if_last_owner(session, user.id)
    await _refuse_if_teaching(session, user.id)
    await revoke_all_families(session, user.id, now)
    await session.execute(delete(PushToken).where(PushToken.user_id == user.id))  # no pushes to a dead account
    await session.execute(delete(PushOutbox).where(PushOutbox.user_id == user.id))
    await leave_upcoming_classes(session, user.id, now)

    mine = select(Participant.id).where(Participant.user_id == user.id)
    # Coaching content about the person is erased (the "middle" option of the legal decision).
    await session.execute(delete(ParticipantNote).where(ParticipantNote.participant_id.in_(mine)))
    await session.execute(
        update(Participant).where(Participant.user_id == user.id).values(name=DELETED_NAME)
    )
    await session.execute(delete(Membership).where(Membership.user_id == user.id))
    await session.execute(delete(LoginAttempt).where(LoginAttempt.email == user.email))
    await session.execute(
        update(Participant).where(Participant.email == user.email).values(email=None)
    )

    # Last, the account itself: a unique address that cannot receive mail (".invalid" is reserved),
    # so the real email is free to register again.
    user.email = f"deleted-{user.id}@deleted.invalid"
    user.name = DELETED_NAME
    user.password_hash = None
    user.deleted_at = now
    await session.flush()


async def erase_from_studio(
    session: AsyncSession, tenant_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    """Treat a person as a deleted user in ONE studio (removal, step 52b; leaving later): the same
    clean-up as `delete_account`, scoped to this studio, in the caller's transaction.

    - **Erased:** the coaching notes about them, their upcoming bookings and waitlist places here,
      and their membership.
    - **Kept, anonymously:** their participant row (renamed, detached from the account, marked
      removed), so past attendance and class reports keep working. Coming back later (a new invite)
      makes a new participant: nothing of the old one is reattached.
    Takes the per-user lock first, like every other change to someone's bookings and tokens.
    """
    now = datetime.now(UTC)
    await lock_user(session, user_id)
    await leave_upcoming_classes(session, user_id, now, tenant_id)
    mine = select(Participant.id).where(
        Participant.tenant_id == tenant_id, Participant.user_id == user_id
    )
    await session.execute(delete(ParticipantNote).where(ParticipantNote.participant_id.in_(mine)))
    await session.execute(
        update(Participant)
        .where(Participant.tenant_id == tenant_id, Participant.user_id == user_id)
        .values(name=DELETED_NAME, user_id=None, removed_at=now)
    )
    await session.execute(
        delete(Membership).where(Membership.tenant_id == tenant_id, Membership.user_id == user_id)
    )
