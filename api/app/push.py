"""Sending push notifications (step 68b). Code that causes a notification writes a `PushOutbox` row in
its own transaction (`queue_waitlist_promotions`, `queue_class_notices`); `send_pending`, run by `POST /cron/tick`, delivers
the rows through a `PushSender`. Like `mailer.py`, tests swap the sender for a fake.

Delivery is at-least-once: if the process dies after Expo accepted a message but before the row is
marked sent, the next tick sends it again. A missed notification is worse than a repeated one here.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Protocol
from zoneinfo import ZoneInfo

import httpx
from fastapi import Depends
from sqlalchemy import delete, exists, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import (
    ClassReport,
    ClassSession,
    ClassType,
    ClassTypeGroup,
    Membership,
    Participant,
    PushOutbox,
    PushToken,
    RefreshToken,
    Rsvp,
    Tenant,
    User,
)

MAX_ATTEMPTS = 5

# A class report is due this long after the class ends, and is only chased for this long: without an
# upper bound the first run would remind about every old class.
REMIND_AFTER = timedelta(hours=1)
REMIND_WITHIN = timedelta(hours=48)
# Members are asked "Are you coming?" once the class is this close (step 70d).
ASK_BEFORE = timedelta(hours=3)
BATCH = 100  # Expo accepts at most 100 messages per request

# What Expo says about a token that no phone answers to any more: the app was uninstalled.
DEAD_TOKEN = "DeviceNotRegistered"

# The words of the notifications, by kind and by the recipient's language (`users.locale`); like the
# invite email, there is no app around a notification to translate a code. Unknown languages get
# English. `*_many` is for a person affected by several classes in one change.
TEXTS = {
    "en": {
        "promoted": {"title": "You're in!", "body": "A seat opened up in {name} on {when}."},
        "cancelled": {"title": "Class cancelled", "body": "{name} on {when} was cancelled."},
        "cancelled_many": {
            "title": "Classes cancelled",
            "body": "{n} of your classes were cancelled.",
        },
        "moved": {"title": "Class time changed", "body": "{name} moved to {when}."},
        "moved_many": {
            "title": "Class times changed",
            "body": "{n} of your classes changed time.",
        },
        "report_due": {
            "title": "Class report due",
            "body": "You haven't written the report for {name} on {when} yet.",
        },
        "class_reminder": {"title": "Are you coming?", "body": "{name} at {when}."},
    },
    "he": {
        "promoted": {"title": "יש לך מקום!", "body": "התפנה מקום בשיעור {name} ב-{when}."},
        "cancelled": {"title": "השיעור בוטל", "body": "השיעור {name} ב-{when} בוטל."},
        "cancelled_many": {"title": "שיעורים בוטלו", "body": "{n} מהשיעורים שלך בוטלו."},
        "moved": {"title": "שעת השיעור השתנתה", "body": "השיעור {name} הוזז ל-{when}."},
        "moved_many": {
            "title": "שעות השיעורים השתנו",
            "body": "{n} מהשיעורים שלך שינו שעה.",
        },
        "report_due": {
            "title": "דוח שיעור חסר",
            "body": "עוד לא כתבת דוח על השיעור {name} מ-{when}.",
        },
        "class_reminder": {"title": "באים?", "body": "{name} ב-{when}."},
    },
}


@dataclass(frozen=True)
class PushMessage:
    to: str  # an Expo push token
    title: str
    body: str
    data: dict


class PushSender(Protocol):
    async def send(self, messages: list[PushMessage]) -> list[str | None]:
        """One answer per message, in order: None if Expo accepted it, else the error code. Raises
        when the request itself failed, in which case nothing is known about any message."""
        ...


# Notifications that carry answer buttons in the app: the category is derived from the type (70e
# registers it on the phone), so the outbox needs no extra column.
CATEGORIES = {"class_reminder": "rsvp"}


def _expo_message(m: "PushMessage") -> dict:
    out = {"to": m.to, "title": m.title, "body": m.body, "data": m.data}
    if category := CATEGORIES.get(m.data.get("type")):
        out["categoryId"] = category
    return out


class ExpoSender:
    def __init__(self, url: str, access_token: str | None) -> None:
        self.url = url
        self.headers = {"Authorization": f"Bearer {access_token}"} if access_token else {}

    async def send(self, messages: list[PushMessage]) -> list[str | None]:
        answers: list[str | None] = []
        async with httpx.AsyncClient(timeout=10, headers=self.headers) as client:
            for i in range(0, len(messages), BATCH):
                batch = messages[i : i + BATCH]
                response = await client.post(
                    self.url,
                    json=[_expo_message(m) for m in batch],
                )
                response.raise_for_status()
                tickets = response.json()["data"]
                if len(tickets) != len(batch):
                    raise ValueError("Expo answered for a different number of messages")
                for ticket in tickets:
                    if ticket["status"] == "ok":
                        answers.append(None)
                    else:
                        answers.append(
                            (ticket.get("details") or {}).get("error") or ticket.get("message")
                        )
        return answers


def get_push_sender() -> PushSender:
    settings = get_settings()
    return ExpoSender(settings.expo_push_url, settings.expo_access_token)


PushSenderDep = Annotated[PushSender, Depends(get_push_sender)]


def _when(starts_at: datetime, timezone: str) -> str:
    # Numeric on purpose: day and month names would need translating, a number reads the same.
    return starts_at.astimezone(ZoneInfo(timezone)).strftime("%d.%m %H:%M")


async def queue_waitlist_promotions(
    session: AsyncSession, session_id: uuid.UUID, participant_ids: list[uuid.UUID]
) -> None:
    """One outbox row per promoted person who has an account (a child added by a parent has none),
    in that person's language. Adds to the caller's transaction; commits nothing."""
    cls = (
        await session.execute(
            select(ClassType.name, ClassSession.starts_at, Tenant.timezone)
            .select_from(ClassSession)
            .join(ClassType, ClassType.id == ClassSession.class_type_id)
            .join(Tenant, Tenant.id == ClassSession.tenant_id)
            .where(ClassSession.id == session_id)
        )
    ).one()
    when = _when(cls.starts_at, cls.timezone)
    people = await session.execute(
        select(Participant.user_id, User.locale)
        .join(User, User.id == Participant.user_id)
        .where(Participant.id.in_(participant_ids))
    )
    for user_id, locale in people:
        text = TEXTS.get(locale, TEXTS["en"])["promoted"]
        session.add(
            PushOutbox(
                user_id=user_id,
                title=text["title"],
                body=text["body"].format(name=cls.name, when=when),
                data={"type": "waitlist_promoted", "session_id": str(session_id)},
            )
        )


# Who has a stake in a class: a seat, a place in line, or an undecided "maybe". Not "not_going".
AFFECTED = ("going", "waitlist", "maybe")


async def queue_class_notices(
    session: AsyncSession, kind: Literal["cancelled", "moved"], session_ids: list[uuid.UUID]
) -> None:
    """Tell the people in these classes that they were cancelled or moved (step 68c). One outbox row
    per person, not per class: someone in two of the classes gets one push that counts them. Classes
    that have already started are skipped, and so are people without an account. Call it after the
    change is flushed (a moved class is read back with its new time), in the same transaction."""
    classes = {
        r.id: r
        for r in await session.execute(
            select(ClassSession.id, ClassType.name, ClassSession.starts_at, Tenant.timezone)
            .select_from(ClassSession)
            .join(ClassType, ClassType.id == ClassSession.class_type_id)
            .join(Tenant, Tenant.id == ClassSession.tenant_id)
            .where(ClassSession.id.in_(session_ids), ClassSession.starts_at > datetime.now(UTC))
        )
    }
    if not classes:
        return
    per_user: dict[uuid.UUID, tuple[str, list[uuid.UUID]]] = {}
    for user_id, locale, sid in await session.execute(
        select(Participant.user_id, User.locale, Rsvp.session_id)
        .select_from(Rsvp)
        .join(Participant, Participant.id == Rsvp.participant_id)
        .join(User, User.id == Participant.user_id)
        .where(Rsvp.session_id.in_(classes), Rsvp.status.in_(AFFECTED))
    ):
        per_user.setdefault(user_id, (locale, []))[1].append(sid)
    for user_id, (locale, sids) in per_user.items():
        words = TEXTS.get(locale, TEXTS["en"])
        if len(sids) == 1:
            cls = classes[sids[0]]
            text = words[kind]
            body = text["body"].format(name=cls.name, when=_when(cls.starts_at, cls.timezone))
            data = {"type": f"class_{kind}", "session_id": str(sids[0])}
        else:
            text = words[f"{kind}_many"]
            body = text["body"].format(n=len(sids))
            data = {"type": f"class_{kind}", "session_ids": sorted(str(i) for i in sids)}
        session.add(PushOutbox(user_id=user_id, title=text["title"], body=body, data=data))


async def queue_report_reminders(session: AsyncSession) -> int:
    """Remind the coach of each class that ended a while ago and still has no report; returns how
    many reminders were queued (step 68d). A class is due when it is scheduled, ended between
    `REMIND_AFTER` and `REMIND_WITHIN` ago, has no report, was never reminded, and had someone going
    or attended (an empty class has nothing to report). The pick and the mark `report_reminded_at`
    are one UPDATE, so a class is reminded once even if two ticks run at the same time (`SKIP LOCKED`
    leaves a class that a booking holds for the next tick). Commits nothing."""
    now = datetime.now(UTC)
    due = (
        select(ClassSession.id)
        .where(
            ClassSession.status == "scheduled",
            ClassSession.report_reminded_at.is_(None),
            ClassSession.ends_at <= now - REMIND_AFTER,
            ClassSession.ends_at > now - REMIND_WITHIN,
            ~exists().where(ClassReport.session_id == ClassSession.id),
            exists().where(
                Rsvp.session_id == ClassSession.id,
                or_(Rsvp.status == "going", Rsvp.attended.is_(True)),
            ),
        )
        .with_for_update(skip_locked=True)
    )
    claimed = list(
        await session.scalars(
            update(ClassSession)
            .where(ClassSession.id.in_(due))
            .values(report_reminded_at=now)
            .returning(ClassSession.id)
        )
    )
    if not claimed:
        return 0
    for row in await session.execute(
        select(
            ClassSession.id,
            ClassSession.coach_id,
            ClassSession.starts_at,
            ClassType.name,
            Tenant.timezone,
            User.locale,
        )
        .select_from(ClassSession)
        .join(ClassType, ClassType.id == ClassSession.class_type_id)
        .join(Tenant, Tenant.id == ClassSession.tenant_id)
        .join(User, User.id == ClassSession.coach_id)
        .where(ClassSession.id.in_(claimed))
    ):
        text = TEXTS.get(row.locale, TEXTS["en"])["report_due"]
        session.add(
            PushOutbox(
                user_id=row.coach_id,
                title=text["title"],
                body=text["body"].format(name=row.name, when=_when(row.starts_at, row.timezone)),
                data={"type": "report_due", "session_id": str(row.id)},
            )
        )
    return len(claimed)


async def queue_rsvp_reminders(session: AsyncSession) -> int:
    """Ask the people who have not answered "Are you coming?" about each class starting within
    `ASK_BEFORE`; returns how many classes were asked (step 70d). A class is due when it is scheduled,
    has not started, was never asked, and is not a booking class that is already full. The pick and
    the mark `rsvp_reminded_at` are one UPDATE, so a class is asked once even if two ticks overlap
    (`SKIP LOCKED` leaves a class a booking holds for the next tick). Each person with an account
    who may see the class (staff see all; a member needs no groups or their own group) and has no
    RSVP or a "maybe" gets one row, except the class's own coach. Commits nothing."""
    now = datetime.now(UTC)
    seats_taken = (
        select(func.count())
        .select_from(Rsvp)
        .where(Rsvp.session_id == ClassSession.id, Rsvp.status == "going")
        .correlate(ClassSession)
        .scalar_subquery()
    )
    due = (
        select(ClassSession.id)
        .join(ClassType, ClassType.id == ClassSession.class_type_id)
        .where(
            ClassSession.status == "scheduled",
            ClassSession.rsvp_reminded_at.is_(None),
            ClassSession.starts_at > now,
            ClassSession.starts_at <= now + ASK_BEFORE,
            or_(
                ClassType.attendance_mode != "booking",
                ClassSession.capacity.is_(None),
                seats_taken < ClassSession.capacity,
            ),
        )
        .with_for_update(of=ClassSession, skip_locked=True)
    )
    claimed = list(
        await session.scalars(
            update(ClassSession)
            .where(ClassSession.id.in_(due))
            .values(rsvp_reminded_at=now)
            .returning(ClassSession.id)
        )
    )
    if not claimed:
        return 0
    for row in await session.execute(
        select(
            ClassSession.id,
            ClassSession.starts_at,
            ClassType.name,
            Tenant.timezone,
            Participant.user_id,
            User.locale,
        )
        .select_from(ClassSession)
        .join(ClassType, ClassType.id == ClassSession.class_type_id)
        .join(Tenant, Tenant.id == ClassSession.tenant_id)
        .join(Participant, Participant.tenant_id == ClassSession.tenant_id)
        .join(
            Membership,
            (Membership.tenant_id == Participant.tenant_id)
            & (Membership.user_id == Participant.user_id),
        )
        .join(User, User.id == Participant.user_id)
        .outerjoin(
            Rsvp,
            (Rsvp.session_id == ClassSession.id) & (Rsvp.participant_id == Participant.id),
        )
        .where(
            ClassSession.id.in_(claimed),
            Participant.removed_at.is_(None),
            Participant.user_id != ClassSession.coach_id,  # nobody is asked about their own class
            or_(Rsvp.participant_id.is_(None), Rsvp.status == "maybe"),
            or_(
                Membership.role != "member",  # staff see every class
                ~select(ClassTypeGroup.group_id)
                .where(ClassTypeGroup.class_type_id == ClassSession.class_type_id)
                .correlate(ClassSession)
                .exists(),
                select(ClassTypeGroup.group_id)
                .where(
                    ClassTypeGroup.class_type_id == ClassSession.class_type_id,
                    ClassTypeGroup.group_id == Participant.group_id,
                )
                .correlate(ClassSession, Participant)
                .exists(),
            ),
        )
    ):
        text = TEXTS.get(row.locale, TEXTS["en"])["class_reminder"]
        session.add(
            PushOutbox(
                user_id=row.user_id,
                title=text["title"],
                body=text["body"].format(name=row.name, when=_when(row.starts_at, row.timezone)),
                data={"type": "class_reminder", "session_id": str(row.id)},
            )
        )
    return len(claimed)


async def send_pending(session: AsyncSession, sender: PushSender) -> int:
    """Deliver the unsent outbox rows; returns how many reached a phone. Takes up to a batch of rows
    with `FOR UPDATE SKIP LOCKED`, so two ticks at once never send the same row twice. Commits.

    A row is done when Expo accepts it for at least one of the person's phones, or when there is no
    phone to try: no token, or no live login (a logout that never reached the server leaves its
    token behind, and a push to a signed-out phone is just noise). Otherwise the row stays, one
    attempt more, until `MAX_ATTEMPTS`. A token Expo calls dead is deleted.
    ponytail: the HTTP call happens inside the transaction, holding the row locks for its length;
    fine for a tick every minute or so, move the send out if it ever has to be fast."""
    rows = (
        await session.scalars(
            select(PushOutbox)
            .where(PushOutbox.sent_at.is_(None), PushOutbox.attempts < MAX_ATTEMPTS)
            .order_by(PushOutbox.created_at)
            .limit(BATCH)
            .with_for_update(skip_locked=True)
        )
    ).all()
    if not rows:
        return 0
    now = datetime.now(UTC)
    live_login = (
        select(RefreshToken.user_id)
        .where(RefreshToken.revoked_at.is_(None), RefreshToken.expires_at > now)
        .distinct()
    )
    tokens: dict[uuid.UUID, list[str]] = {}
    for user_id, token in await session.execute(
        select(PushToken.user_id, PushToken.token).where(
            PushToken.user_id.in_({r.user_id for r in rows}), PushToken.user_id.in_(live_login)
        )
    ):
        tokens.setdefault(user_id, []).append(token)

    wanted = [(row, t) for row in rows for t in tokens.get(row.user_id, [])]
    for row in rows:
        if row.user_id not in tokens:
            row.sent_at, row.last_error = now, "no_device"

    try:
        answers = await sender.send([PushMessage(t, r.title, r.body, r.data) for r, t in wanted])
    except (httpx.HTTPError, ValueError, KeyError) as error:
        for row in {r.id: r for r, _ in wanted}.values():
            row.attempts += 1
            row.last_error = f"{type(error).__name__}: {error}"[:500]
        await session.commit()
        return 0

    delivered: set[uuid.UUID] = set()
    failed: dict[uuid.UUID, str] = {}
    dead: list[str] = []
    for (row, token), error in zip(wanted, answers, strict=True):
        if error is None:
            delivered.add(row.id)
        else:
            failed.setdefault(row.id, error)
            if error == DEAD_TOKEN:
                dead.append(token)
    for row in {r.id: r for r, _ in wanted}.values():
        if row.id in delivered:
            row.sent_at, row.last_error = now, None
        else:
            row.attempts += 1
            row.last_error = failed[row.id][:500]
    if dead:
        await session.execute(delete(PushToken).where(PushToken.token.in_(dead)))
    await session.commit()
    return len(delivered)
