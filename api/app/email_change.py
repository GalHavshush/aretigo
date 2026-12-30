"""Changing your own email (step 58b): asking for it from the new address's inbox, then confirming.

Nothing changes until the link mailed to the NEW address is opened, so a typo cannot lock anyone
out and nobody can take over an address they do not read. Like a password reset, the one-time
token is the credential for the confirm step, so it needs no login.
"""

import logging
import smtplib
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import lock_user, revoke_all_families
from app.config import get_settings
from app.db import get_session
from app.deps import CurrentUser, refuse_if_demo
from app.mailer import Email, MailerDep
from app.models import EmailChange, Invite, User
from app.security import generate_refresh_token, hash_refresh_token, verify_password

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/me/email", tags=["me"])

CHANGE_TTL = timedelta(hours=1)

# The words of the mail, in the person's own language (users.locale). Others get English.
EMAILS = {
    "en": {
        "subject": "Confirm your new Aretigo email",
        "body": (
            "Hi {name},\n\nYou asked to use this address for your Aretigo account.\n\n"
            "Open this link on your phone to confirm it:\n{link}\n\n"
            "The link works once and expires in 1 hour. If it was not you, ignore this email: "
            "your account stays as it is.\n"
        ),
    },
    "he": {
        "subject": "אישור כתובת האימייל החדשה שלך ב-Aretigo",
        "body": (
            "שלום {name},\n\nביקשת להשתמש בכתובת הזו עבור החשבון שלך ב-Aretigo.\n\n"
            "פתחו את הקישור הזה בטלפון כדי לאשר אותה:\n{link}\n\n"
            "הקישור תקף לשימוש חד-פעמי ופג תוך שעה. אם לא ביקשתם, התעלמו מההודעה הזו: "
            "החשבון נשאר כפי שהוא.\n"
        ),
    },
}


class ChangeEmailIn(BaseModel):
    current_password: str
    new_email: EmailStr


@router.post("", status_code=202)
async def request_email_change(
    body: ChangeEmailIn,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
    mailer: MailerDep,
) -> Response:
    """Mail a one-time link to the new address; the account's email changes only when it is opened.

    Confirmed with the current password: a wrong one is `403 invalid_password`, and an account
    without a password cannot confirm (`409 reauthentication_unavailable`). An address that is the
    current one is `422 email_unchanged`; one that already belongs to an account is
    `409 email_taken` (the caller is logged in and has proven the password, so saying so is
    acceptable). Asking again replaces the earlier link. The link expires in 1 hour. A failed send
    is `502 email_failed` and leaves nothing behind. A shared login of the public demo is
    `403 demo_account`.
    """
    refuse_if_demo(user)
    if user.password_hash is None:
        raise HTTPException(status_code=409, detail="reauthentication_unavailable")
    if not await run_in_threadpool(verify_password, body.current_password, user.password_hash):
        raise HTTPException(status_code=403, detail="invalid_password")
    new_email = body.new_email.strip().lower()
    if new_email == user.email:
        raise HTTPException(status_code=422, detail="email_unchanged")
    if await session.scalar(select(User.id).where(User.email == new_email)) is not None:
        raise HTTPException(status_code=409, detail="email_taken")

    # Replace, not add: the unique index allows one pending change per user.
    await session.execute(
        delete(EmailChange).where(EmailChange.user_id == user.id, EmailChange.used_at.is_(None))
    )
    token = generate_refresh_token()  # 256 random bits, hashed like a refresh token
    session.add(
        EmailChange(
            user_id=user.id,
            new_email=new_email,
            token_hash=hash_refresh_token(token),
            expires_at=datetime.now(UTC) + CHANGE_TTL,
        )
    )
    try:
        await session.flush()  # the row exists (and the index has spoken) before the mail leaves
    except IntegrityError:
        # Two requests from one user at the same moment: the other one's link is the live one.
        await session.rollback()
        raise HTTPException(status_code=409, detail="change_already_pending") from None

    words = EMAILS.get(user.locale, EMAILS["en"])
    link = f"{get_settings().email_change_link_base}?token={token}"
    try:
        await mailer.send(
            Email(
                to=new_email,
                subject=words["subject"],
                body=words["body"].format(name=user.name, link=link),
            )
        )
    except (OSError, smtplib.SMTPException):
        await session.rollback()  # no email, no link: nobody could ever open it
        logger.exception("could not send an email-change email")
        raise HTTPException(status_code=502, detail="email_failed") from None
    await session.commit()
    return Response(status_code=202)


class ConfirmIn(BaseModel):
    token: str


@router.post("/confirm", status_code=204)
async def confirm_email_change(
    body: ConfirmIn, session: Annotated[AsyncSession, Depends(get_session)]
) -> Response:
    """Open the link from the new address: the account's email becomes that address.

    No login: the one-time token is the credential. A token that is unknown, expired, already
    used or replaced by a newer request is the same `404 email_change_not_found`, and so is one
    whose account has been deleted since. An address that was taken by someone else meanwhile is
    `409 email_taken` and the link stays unused. On success the email is replaced, the link is
    used up and every login of the account is ended (all devices); the person signs in again with
    the new address.
    """
    # Locked: two requests with one link take turns, so the second finds it used.
    change = await session.scalar(
        select(EmailChange)
        .where(EmailChange.token_hash == hash_refresh_token(body.token))
        .with_for_update()
    )
    now = datetime.now(UTC)
    if change is None or change.used_at is not None or change.expires_at <= now:
        raise HTTPException(status_code=404, detail="email_change_not_found")
    user = await session.get(User, change.user_id)
    if user.deleted_at is not None:
        raise HTTPException(status_code=404, detail="email_change_not_found")

    await lock_user(session, user.id)
    # The invites this account accepted hold the old address, and nothing else ties them to the
    # account: deleting it later could not find them (step 84). One still waiting is the studio's.
    await session.execute(
        delete(Invite).where(Invite.email == user.email, Invite.accepted_at.is_not(None))
    )
    user.email = change.new_email
    change.used_at = now
    try:
        await session.flush()
    except IntegrityError:
        # users.email is unique: someone took the address between the request and now.
        await session.rollback()
        raise HTTPException(status_code=409, detail="email_taken") from None
    await revoke_all_families(session, user.id, now)
    await session.commit()
    return Response(status_code=204)
