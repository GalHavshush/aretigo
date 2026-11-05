import smtplib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, EmailStr
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_session
from app.deps import TenantContext, require_role
from app.mailer import Email, MailerDep
from app.models import Group, Invite, Membership, Tenant, User
from app.security import generate_refresh_token, hash_refresh_token

router = APIRouter(prefix="/invites", tags=["invites"])

OwnerCtx = Annotated[TenantContext, Depends(require_role("owner"))]

INVITE_TTL = timedelta(days=7)

# The words of the invite email, by studio language. The one place the API writes user-facing text:
# an email has no app around it to translate codes. A studio whose language is not here gets English.
EMAILS = {
    "en": {
        "subject": "{inviter} invited you to {studio}",
        "body": (
            "Hi,\n\n{inviter} invited you to join {studio} on Aretigo as {role}.\n\n"
            "Open this link on your phone to set up your account:\n{link}\n\n"
            "The link works once and expires in 7 days.\n"
        ),
        "roles": {"owner": "an owner", "coach": "a coach", "member": "a member"},
    },
    "he": {
        "subject": "הזמנה להצטרף ל-{studio}",
        "body": (
            "שלום,\n\n{inviter} הזמין/ה אותך להצטרף ל-{studio} ב-Aretigo בתפקיד {role}.\n\n"
            "פתחו את הקישור הזה בטלפון כדי להגדיר את החשבון שלכם:\n{link}\n\n"
            "הקישור תקף לשימוש חד-פעמי ופג תוך 7 ימים.\n"
        ),
        "roles": {"owner": "מנהל/ת", "coach": "מאמן/ת", "member": "מתאמן/ת"},
    },
}


class InviteIn(BaseModel):
    email: EmailStr
    role: Literal["owner", "coach", "member"]
    group_id: uuid.UUID


class InviteOut(BaseModel):
    """The token is deliberately not here: it exists only in the email."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: str
    group_id: uuid.UUID
    expires_at: datetime


def invite_email(
    tenant: Tenant, inviter: User, invite: Invite, token: str, link_base: str
) -> Email:
    words = EMAILS.get(tenant.default_locale, EMAILS["en"])
    fields = {
        "inviter": inviter.name,
        "studio": tenant.name,
        "role": words["roles"][invite.role],
        "link": f"{link_base}?token={token}",
    }
    return Email(
        to=invite.email,
        subject=words["subject"].format(**fields),
        body=words["body"].format(**fields),
    )


@router.post("", status_code=201)
async def create_invite(
    body: InviteIn,
    ctx: OwnerCtx,
    session: Annotated[AsyncSession, Depends(get_session)],
    mailer: MailerDep,
) -> InviteOut:
    """Invite an email to the studio named by `X-Tenant-Id`, in a role and a group. Owner only.

    The email carries a one-time link; the token in it is stored only as a hash. Inviting an email
    that already has a pending invite replaces it (the old link stops working), which is also how a
    resend works. An email that already belongs to a member is `409 already_member`; a group of
    another studio is `422 invalid_group`. If the email cannot be sent the invite is not kept
    (`502 email_failed`).
    """
    email = body.email.strip().lower()
    tenant = await session.get(Tenant, ctx.tenant_id)
    if (
        await session.scalar(
            select(Group.id).where(Group.id == body.group_id, Group.tenant_id == ctx.tenant_id)
        )
        is None
    ):
        raise HTTPException(status_code=422, detail="invalid_group")
    already_member = await session.scalar(
        select(Membership.id)
        .join(User, User.id == Membership.user_id)
        .where(Membership.tenant_id == ctx.tenant_id, User.email == email)
    )
    if already_member is not None:
        raise HTTPException(status_code=409, detail="already_member")

    # Replace, not add: the unique index allows one pending invite per studio and email.
    await session.execute(
        delete(Invite).where(
            Invite.tenant_id == ctx.tenant_id, Invite.email == email, Invite.accepted_at.is_(None)
        )
    )
    token = generate_refresh_token()  # 256 random bits; hashed the same way as a refresh token
    invite = Invite(
        tenant_id=ctx.tenant_id,
        email=email,
        role=body.role,
        group_id=body.group_id,
        token_hash=hash_refresh_token(token),
        expires_at=datetime.now(UTC) + INVITE_TTL,
        invited_by=ctx.user.id,
    )
    session.add(invite)
    try:
        await session.flush()  # the row exists (and the index has spoken) before the mail leaves
    except IntegrityError as error:
        # Two invites for the same email at the same moment: the other one got there first.
        if "uq_invites_pending_tenant_email" not in str(error.orig):
            raise
        raise HTTPException(status_code=409, detail="invite_already_pending")
    created = InviteOut.model_validate(invite)  # read before commit, which expires `invite`

    try:
        await mailer.send(
            invite_email(tenant, ctx.user, invite, token, get_settings().invite_link_base)
        )
    except (OSError, smtplib.SMTPException):
        # No email, no invite: otherwise the owner would see a pending invite nobody can open.
        await session.rollback()
        raise HTTPException(status_code=502, detail="email_failed")
    await session.commit()
    return created
