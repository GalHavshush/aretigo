import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings, get_settings
from app.db import get_session
from app.models import ClassSeries, LoginAttempt
from app.push import PushSenderDep, queue_report_reminders, queue_rsvp_reminders, send_pending
from app.series import generate_sessions

router = APIRouter(prefix="/cron", tags=["cron"])


def require_cron_secret(
    settings: Annotated[Settings, Depends(get_settings)],
    x_cron_secret: Annotated[str | None, Header()] = None,
) -> None:
    """A timer, not a person, calls this: it proves itself with the shared secret. A missing or wrong
    one gets `404`, so the route looks absent to anyone probing. `compare_digest` takes the same time
    however many characters match."""
    if x_cron_secret is None or not secrets.compare_digest(
        x_cron_secret.encode(), settings.cron_secret.encode()
    ):
        raise HTTPException(status_code=404, detail="Not Found")


class TickOut(BaseModel):
    series: int  # how many weekly classes were looked at
    created: int  # how many sessions were added in all
    reminders_queued: int  # how many coaches were reminded to write a class report
    rsvp_reminders_queued: int  # how many classes members were asked "Are you coming?" about
    pushes_sent: int  # how many queued notifications reached a phone


@router.post("/tick", dependencies=[Depends(require_cron_secret)])
async def tick(
    session: Annotated[AsyncSession, Depends(get_session)], sender: PushSenderDep
) -> TickOut:
    """Scheduled work, safe to call as often as you like. Five jobs, in this order:

    1. Top up every weekly class that has not ended to its four-week horizon, in every studio (each
       series knows its own studio). Add-only: nothing is ever deleted, and a session that exists
       is left as it is. One commit per series, so a failing series does not undo the others (it is
       skipped and the rest go on).
    2. Remind the coach of each class that ended without a report (`queue_report_reminders`; 68d).
    3. Ask members "Are you coming?" about classes starting within three hours
       (`queue_rsvp_reminders`; 70d).
    4. Delete login failures older than the lock-out window (`LoginAttempt`; step 80a).
    5. Send the push notifications waiting in the outbox (`push.py`; step 68b), those just queued
       included.

    ponytail: no per-studio filter and no run log; add them when there are more jobs."""
    today = datetime.now(UTC).date()
    ids = (
        await session.scalars(
            select(ClassSeries.id).where(
                or_(ClassSeries.last_date.is_(None), ClassSeries.last_date >= today)
            )
        )
    ).all()
    created = 0
    for series_id in ids:
        row = await session.scalar(
            select(ClassSeries).where(ClassSeries.id == series_id).with_for_update()
        )
        if row is None:  # deleted since the list was read
            continue
        try:
            created += await generate_sessions(session, row)
            await session.commit()
        except SQLAlchemyError:  # one bad series must not stop the rest
            await session.rollback()
    reminders_queued = await queue_report_reminders(session)
    rsvp_reminders_queued = await queue_rsvp_reminders(session)
    cutoff = datetime.now(UTC) - timedelta(minutes=get_settings().login_lockout_minutes)
    await session.execute(delete(LoginAttempt).where(LoginAttempt.created_at <= cutoff))
    await session.commit()
    pushes_sent = await send_pending(session, sender)
    return TickOut(
        series=len(ids),
        created=created,
        reminders_queued=reminders_queued,
        rsvp_reminders_queued=rsvp_reminders_queued,
        pushes_sent=pushes_sent,
    )
