"""Sending push notifications (step 68b). Code that causes a notification writes a `PushOutbox` row in
its own transaction (`queue_waitlist_promotions`); `send_pending`, run by `POST /cron/tick`, delivers
the rows through a `PushSender`. Like `mailer.py`, tests swap the sender for a fake.

Delivery is at-least-once: if the process dies after Expo accepted a message but before the row is
marked sent, the next tick sends it again. A missed notification is worse than a repeated one here.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated, Protocol
from zoneinfo import ZoneInfo

import httpx
from fastapi import Depends
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import (
    ClassSession,
    ClassType,
    Participant,
    PushOutbox,
    PushToken,
    RefreshToken,
    Tenant,
    User,
)

MAX_ATTEMPTS = 5
BATCH = 100  # Expo accepts at most 100 messages per request

# What Expo says about a token that no phone answers to any more: the app was uninstalled.
DEAD_TOKEN = "DeviceNotRegistered"

# The words of the notifications, by the recipient's language (`users.locale`); like the invite email,
# there is no app around a notification to translate a code. Unknown languages get English.
TEXTS = {
    "en": {
        "title": "You're in!",
        "waitlist_promoted": "A seat opened up in {name} on {when}.",
    },
    "he": {
        "title": "יש לך מקום!",
        "waitlist_promoted": "התפנה מקום בשיעור {name} ב-{when}.",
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
                    json=[
                        {"to": m.to, "title": m.title, "body": m.body, "data": m.data}
                        for m in batch
                    ],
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
    # Numeric on purpose: day and month names would need translating, a number reads the same.
    when = cls.starts_at.astimezone(ZoneInfo(cls.timezone)).strftime("%d.%m %H:%M")
    people = await session.execute(
        select(Participant.user_id, User.locale)
        .join(User, User.id == Participant.user_id)
        .where(Participant.id.in_(participant_ids))
    )
    for user_id, locale in people:
        text = TEXTS.get(locale, TEXTS["en"])
        session.add(
            PushOutbox(
                user_id=user_id,
                title=text["title"],
                body=text["waitlist_promoted"].format(name=cls.name, when=when),
                data={"type": "waitlist_promoted", "session_id": str(session_id)},
            )
        )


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
