import smtplib
import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints, model_validator
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import TokenResponse, issue_refresh_token
from app.config import get_settings
from app.db import get_session
from app.deps import TenantContext, require_role
from app.mailer import Email, MailerDep
from app.models import Group, Invite, Membership, Participant, Tenant, User
from app.password_rules import password_problem
from app.security import (
    DUMMY_HASH,
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.text import NoNul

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
    # Without a `participant_id` all three are needed. With one (a walk-in, step 57b) the role is
    # member, the group is the walk-in's own and the email may come from the walk-in.
    email: EmailStr | None = None
    role: Literal["owner", "coach", "member"] | None = None
    group_id: uuid.UUID | None = None
    participant_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def whole_unless_for_a_walk_in(self):
        if self.participant_id is None and None in (self.email, self.role, self.group_id):
            raise ValueError("email, role and group_id are required without a participant_id")
        return self


class InviteOut(BaseModel):
    """The token is deliberately not here: it exists only in the email."""

    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    role: str
    group_id: uuid.UUID
    participant_id: uuid.UUID | None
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

    For a walk-in (step 57b) send their `participant_id`: the email may be left out (the walk-in's
    own is used, `422 email_required` if there is none), the role is member and the group is theirs.
    Accepting then gives the account the walk-in's participant, so their attendance and notes stay.
    A participant that is not a walk-in of this studio is `404 participant_not_found`; inviting the
    same walk-in again replaces their pending link.
    """
    tenant = await session.get(Tenant, ctx.tenant_id)
    role, group_id, email = body.role, body.group_id, body.email
    if body.participant_id is not None:
        walk_in = await session.scalar(
            select(Participant).where(
                Participant.id == body.participant_id,
                Participant.tenant_id == ctx.tenant_id,
                Participant.user_id.is_(None),
                Participant.removed_at.is_(None),
            )
        )
        if walk_in is None:
            raise HTTPException(status_code=404, detail="participant_not_found")
        role, group_id, email = "member", walk_in.group_id, email or walk_in.email
        if email is None:
            raise HTTPException(status_code=422, detail="email_required")
    email = email.strip().lower()
    if (
        await session.scalar(
            select(Group.id).where(Group.id == group_id, Group.tenant_id == ctx.tenant_id)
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

    # Replace, not add: the unique index allows one pending invite per studio and email, and a
    # walk-in has one live link, whatever email it went to. ponytail: two walk-ins sharing an email
    # replace each other's invite; the app lists who has one pending if that ever matters.
    same_person = Invite.email == email
    if body.participant_id is not None:
        same_person = or_(same_person, Invite.participant_id == body.participant_id)
    await session.execute(
        delete(Invite).where(
            Invite.tenant_id == ctx.tenant_id, same_person, Invite.accepted_at.is_(None)
        )
    )
    token = generate_refresh_token()  # 256 random bits; hashed the same way as a refresh token
    invite = Invite(
        tenant_id=ctx.tenant_id,
        email=email,
        role=role,
        group_id=group_id,
        participant_id=body.participant_id,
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


Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), NoNul]


async def usable_invite(session: AsyncSession, token: str, lock: bool = False) -> Invite:
    """The pending, unexpired invite a token belongs to, or `404 invite_not_found`. A token that is
    unknown, expired or already used is the same answer, so nobody can tell which tokens exist.
    `lock` holds the row until the transaction ends, so two requests for one link take turns."""
    query = select(Invite).where(Invite.token_hash == hash_refresh_token(token))
    invite = await session.scalar(query.with_for_update() if lock else query)
    if invite is None or invite.accepted_at is not None or invite.expires_at <= datetime.now(UTC):
        raise HTTPException(status_code=404, detail="invite_not_found")
    return invite


class AcceptIn(BaseModel):
    token: str
    password: str
    # The version of the user agreement and privacy policy (`GET /legal`) the person agreed to; must be
    # the current one.
    legal_version: str
    # Needed to create a new account; ignored when the email already has one.
    name: Name | None = None


@router.post("/accept")
async def accept_invite(
    body: AcceptIn, session: Annotated[AsyncSession, Depends(get_session)]
) -> TokenResponse:
    """Use the link from an invite email. No login: the one-time token is the credential.

    A token that is unknown, expired or already used is the same `404 invite_not_found`. The
    `legal_version` must be the current one (`422 legal_version_mismatch`, and the link
    stays usable); the time and version are stored on the new membership. If the
    invited email has no account, `name` and a `password` that follows the password rules create
    one (`422 name_required`, `password_too_short`, `password_too_long`, `password_needs_lowercase`,
    `password_needs_uppercase`, `password_needs_digit`, `password_needs_symbol`);
    if it has one, its current `password` is checked like a login (`401 invalid_credentials`).
    Either way the person joins the studio in the invited role and group and gets login tokens.
    """
    # Locked: two requests with the same link take turns, so the second one sees it used.
    invite = await usable_invite(session, body.token, lock=True)
    # Before anything is created: a refused consent leaves the link usable and writes nothing.
    if body.legal_version != get_settings().legal_version:
        raise HTTPException(status_code=422, detail="legal_version_mismatch")
    now = datetime.now(UTC)
    # A walk-in taken over meanwhile (linked by another link, or removed) kills the link. Locked
    # after the invite, always in that order, so two accepts never wait on each other.
    walk_in = None
    if invite.participant_id is not None:
        walk_in = await session.scalar(
            select(Participant)
            .where(
                Participant.id == invite.participant_id, Participant.tenant_id == invite.tenant_id
            )
            .with_for_update()
        )
        if walk_in is None or walk_in.user_id is not None or walk_in.removed_at is not None:
            raise HTTPException(status_code=404, detail="invite_not_found")
    tenant = await session.get(Tenant, invite.tenant_id)
    user = await session.scalar(select(User).where(User.email == invite.email))
    if user is None:
        if body.name is None:
            raise HTTPException(status_code=422, detail="name_required")
        if problem := password_problem(body.password):
            raise HTTPException(status_code=422, detail=problem)
        user = User(
            email=invite.email,
            name=body.name,
            locale=tenant.default_locale,
            # In a thread: argon2 is deliberately slow and would block every other request.
            password_hash=await run_in_threadpool(hash_password, body.password),
        )
        session.add(user)
        try:
            await session.flush()
        except IntegrityError as error:
            # The same email became an account a moment ago (another studio's invite, same instant).
            if "users_email_key" not in str(error.orig):
                raise
            raise HTTPException(status_code=409, detail="account_conflict")
    else:
        # Same check, same answer and same cost as login: a wrong password reveals nothing more.
        password_ok = await run_in_threadpool(
            verify_password, body.password, user.password_hash or DUMMY_HASH
        )
        if not (user.password_hash and password_ok):
            raise HTTPException(
                status_code=401,
                detail="invalid_credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        already_member = await session.scalar(
            select(Membership.id).where(
                Membership.tenant_id == invite.tenant_id, Membership.user_id == user.id
            )
        )
        if already_member is not None:
            raise HTTPException(status_code=409, detail="already_member")

    # Membership and participant always come together (a participant is what attendance and notes
    # attach to), and the invite is used up in the same transaction.
    session.add(
        Membership(
            tenant_id=invite.tenant_id,
            user_id=user.id,
            role=invite.role,
            consented_at=now,
            consent_version=body.legal_version,
        )
    )
    if walk_in is not None:
        # The walk-in's history (attendance, reports, notes) hangs on this row, so the account
        # takes the row over; it keeps the name staff gave it.
        walk_in.user_id = user.id
        walk_in.email = None
    else:
        session.add(
            Participant(
                tenant_id=invite.tenant_id,
                user_id=user.id,
                name=user.name,
                group_id=invite.group_id,
            )
        )
    invite.accepted_at = now
    access_token = create_access_token(user.id)
    refresh_token = await issue_refresh_token(session, user.id)
    await session.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


class PreviewIn(BaseModel):
    token: str


class PreviewOut(BaseModel):
    """What the app needs to show before the person types anything. Never the token or its hash."""

    email: str
    studio_name: str
    role: str
    # True: ask for the account's current password. False: ask for a name and a new password.
    has_account: bool


@router.post("/preview")
async def preview_invite(
    body: PreviewIn, session: Annotated[AsyncSession, Depends(get_session)]
) -> PreviewOut:
    """What an invite link is for: the studio, the role, the email and whether that email already
    has an account. No login; the token is the credential, and a token that is unknown, expired or
    already used is `404 invite_not_found`. Read-only: nothing is changed.

    A POST with the token in the body, not a GET with it in the URL: URLs end up in access logs and
    browser history, bodies do not.
    """
    invite = await usable_invite(session, body.token)
    studio_name = await session.scalar(select(Tenant.name).where(Tenant.id == invite.tenant_id))
    has_account = (
        await session.scalar(select(User.id).where(User.email == invite.email)) is not None
    )
    return PreviewOut(
        email=invite.email,
        studio_name=studio_name,
        role=invite.role,
        has_account=has_account,
    )
