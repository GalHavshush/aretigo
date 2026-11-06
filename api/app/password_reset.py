"""Forgotten passwords (step 51). This file: asking for a reset link (51a).

The request answers the same `202` whoever asks and whatever the email is, so nobody can use it
to find out which emails have an account. The one-time link goes to the email's inbox only.
"""

import logging
import smtplib
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, EmailStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.mailer import Email, MailerDep
from app.models import PasswordReset, User
from app.security import generate_refresh_token, hash_refresh_token

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth/password-reset", tags=["auth"])

RESET_TTL = timedelta(hours=1)

# The words of the reset email, in the person's own language (users.locale). Others get English.
EMAILS = {
    "en": {
        "subject": "Reset your Aretigo password",
        "body": (
            "Hi {name},\n\nSomeone asked to reset the password of your Aretigo account.\n\n"
            "Open this link on your phone to choose a new one:\n{link}\n\n"
            "The link works once and expires in 1 hour. If it was not you, ignore this email: "
            "your password stays as it is.\n"
        ),
    },
    "he": {
        "subject": "איפוס הסיסמה שלך ב-Aretigo",
        "body": (
            "שלום {name},\n\nמישהו ביקש לאפס את הסיסמה של החשבון שלך ב-Aretigo.\n\n"
            "פתחו את הקישור הזה בטלפון כדי לבחור סיסמה חדשה:\n{link}\n\n"
            "הקישור תקף לשימוש חד-פעמי ופג תוך שעה. אם לא ביקשתם, התעלמו מההודעה: "
            "הסיסמה נשארת כפי שהיא.\n"
        ),
    },
}


class ResetRequest(BaseModel):
    email: EmailStr


def reset_email(user: User, token: str, link_base: str) -> Email:
    words = EMAILS.get(user.locale, EMAILS["en"])
    link = f"{link_base}?token={token}"
    return Email(
        to=user.email,
        subject=words["subject"],
        body=words["body"].format(name=user.name, link=link),
    )


@router.post("/request", status_code=202)
async def request_reset(
    body: ResetRequest,
    session: Annotated[AsyncSession, Depends(get_session)],
    mailer: MailerDep,
) -> Response:
    """Email a one-time link for choosing a new password.

    Always `202` with an empty body: for an unknown email, an account without a password or a
    deleted one nothing is sent, and the answer is the same. Asking again replaces the earlier
    link, so only the newest works. The token is stored only as a hash and expires in 1 hour.
    If the email cannot be sent the link is not kept and the answer is still `202` (an error here
    would reveal that the account exists); the failure goes to the log.
    """
    email = body.email.strip().lower()
    user = await session.scalar(select(User).where(User.email == email))
    if user is None or user.password_hash is None or user.deleted_at is not None:
        return Response(status_code=202)

    # Replace, not add: the unique index allows one pending reset per user.
    await session.execute(
        delete(PasswordReset).where(
            PasswordReset.user_id == user.id, PasswordReset.used_at.is_(None)
        )
    )
    token = generate_refresh_token()  # 256 random bits, hashed like a refresh token
    session.add(
        PasswordReset(
            user_id=user.id,
            token_hash=hash_refresh_token(token),
            expires_at=datetime.now(UTC) + RESET_TTL,
        )
    )
    try:
        await session.flush()  # the row exists (and the index has spoken) before the mail leaves
    except IntegrityError:
        # Two requests for one user at the same moment: the other one's link is the live one.
        await session.rollback()
        return Response(status_code=202)

    try:
        await mailer.send(reset_email(user, token, get_settings().reset_link_base))
    except (OSError, smtplib.SMTPException):
        await session.rollback()  # no email, no link: nobody could ever open it
        logger.exception("could not send a password-reset email")
        return Response(status_code=202)
    await session.commit()
    return Response(status_code=202)
