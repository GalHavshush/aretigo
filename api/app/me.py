import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import TokenResponse, issue_refresh_token, lock_user, revoke_all_families
from app.db import get_session
from app.deletion import delete_account
from app.deps import CurrentUser, refuse_if_demo
from app.models import Membership, Participant, Tenant, User
from app.password_rules import password_problem
from app.security import create_access_token, hash_password, verify_password
from app.text import NoNul

router = APIRouter(tags=["me"])


# These are the only fields that ever leave the API. Returning the User row directly would send
# every column, password_hash included; a response model makes the public shape explicit.
class TenantOut(BaseModel):
    id: uuid.UUID
    name: str
    slug: str


class MembershipOut(BaseModel):
    tenant: TenantOut
    role: str
    # Who they are in this studio: what attendance, reports and the timeline attach to. The app
    # needs it to open the person's own timeline. Null only if the membership has no participant
    # (the seed and the migrations always make one), so /me never fails over it.
    participant_id: uuid.UUID | None


class MeResponse(BaseModel):
    id: uuid.UUID
    email: str
    name: str
    locale: str
    memberships: list[MembershipOut]


@router.get("/me")
async def me(
    user: CurrentUser, session: Annotated[AsyncSession, Depends(get_session)]
) -> MeResponse:
    """The logged-in user's profile and the studios they belong to, with their role in each.

    Requires `Authorization: Bearer <access token>`; otherwise `401`.
    """
    # A join instead of ORM relationship()s: one query, and no new concept yet.
    rows = await session.execute(
        select(Tenant, Membership.role, Participant.id)
        .join(Membership, Membership.tenant_id == Tenant.id)
        # (tenant_id, user_id) is unique on participants, so this adds a column and never a row.
        .outerjoin(
            Participant,
            (Participant.tenant_id == Tenant.id) & (Participant.user_id == Membership.user_id),
        )
        .where(Membership.user_id == user.id)
        .order_by(Tenant.name)
    )
    return MeResponse(
        id=user.id,
        email=user.email,
        name=user.name,
        locale=user.locale,
        memberships=[
            MembershipOut(
                tenant=TenantOut.model_validate(tenant, from_attributes=True),
                role=role,
                participant_id=participant_id,
            )
            for tenant, role, participant_id in rows
        ],
    )


class DeleteAccountRequest(BaseModel):
    password: str


class ProfileIn(BaseModel):
    """A field that is left out stays unchanged; neither can be null."""

    name: (
        Annotated[
            str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), NoNul
        ]
        | None
    ) = None
    locale: Literal["en", "he"] | None = None  # the languages the emails and pushes are written in

    @model_validator(mode="after")
    def nothing_can_be_cleared(self) -> "ProfileIn":
        for field in self.model_fields_set:
            if getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self


@router.patch("/me")
async def update_me(
    body: ProfileIn, user: CurrentUser, session: Annotated[AsyncSession, Depends(get_session)]
) -> MeResponse:
    """Change the logged-in user's own name, language, or both. Returns the profile as `GET /me`
    does.

    Only the account's name changes. The name each studio recorded for them (their participant)
    stays, so notes and timelines read the same as before. A blank or over-long name is `422`.
    `locale` is the language of the emails and notifications sent to them from now on: `en` or `he`,
    anything else is `422`.
    """
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(user, field, value)
    # Built before the commit: commit expires `user`, and reading it afterwards would query.
    profile = await me(user, session)
    await session.commit()
    return profile


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


@router.put("/me/password")
async def change_password(
    body: ChangePasswordIn,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> TokenResponse:
    """Change the logged-in user's own password, confirmed with the current one.

    Every login of the account ends (all devices), and this device gets a fresh pair of tokens in
    the answer so the person stays signed in here. A wrong current password is
    `403 invalid_password`; an account without a password cannot be confirmed
    (`409 reauthentication_unavailable`); a new password that breaks the rules is `422` with the
    code from `password_rules.py`, and `422 password_unchanged` when it equals the current one. A
    shared login of the public demo is `403 demo_account`.
    """
    refuse_if_demo(user)
    if user.password_hash is None:
        raise HTTPException(status_code=409, detail="reauthentication_unavailable")
    # Argon2 is deliberately slow: off the event loop, as login does.
    if not await run_in_threadpool(verify_password, body.current_password, user.password_hash):
        raise HTTPException(status_code=403, detail="invalid_password")
    if body.new_password == body.current_password:
        raise HTTPException(status_code=422, detail="password_unchanged")
    if problem := password_problem(body.new_password):
        raise HTTPException(status_code=422, detail=problem)

    new_hash = await run_in_threadpool(hash_password, body.new_password)
    # The user lock makes a login or refresh in flight take turns with this (see `login`): one that
    # checked the old password waits here, then finds the new hash and is refused.
    await lock_user(session, user.id)
    # Two changes at once: the second must have checked against the password the first replaced.
    stored = await session.scalar(select(User.password_hash).where(User.id == user.id))
    if stored != user.password_hash:
        raise HTTPException(status_code=403, detail="invalid_password")
    user.password_hash = new_hash
    await revoke_all_families(session, user.id, datetime.now(UTC))
    user_id = user.id
    refresh_token = await issue_refresh_token(session, user_id)
    await session.commit()
    return TokenResponse(access_token=create_access_token(user_id), refresh_token=refresh_token)


@router.delete("/me", status_code=204)
async def delete_me(
    body: DeleteAccountRequest,
    user: CurrentUser,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> None:
    """Delete the logged-in user's own account, confirmed with their current password.

    This cannot be undone. Everything that identifies them is erased or anonymized in one
    transaction (see `app/deletion.py` for exactly what), and every login of theirs stops working
    at once. A wrong password is `403 invalid_password`; an account without a password cannot be
    confirmed yet (`409 reauthentication_unavailable`; Google/Apple accounts, step 53); the only
    owner of a studio that still has other members gets `409 transfer_ownership_first`, and a coach
    with an upcoming class or a running series (in any studio) gets `409 coach_has_upcoming_classes`.
    A shared login of the public demo is `403 demo_account`.
    """
    refuse_if_demo(user)
    if user.password_hash is None:
        raise HTTPException(status_code=409, detail="reauthentication_unavailable")
    # Argon2 is deliberately slow: run it off the event loop, as login does.
    if not await run_in_threadpool(verify_password, body.password, user.password_hash):
        raise HTTPException(status_code=403, detail="invalid_password")
    await delete_account(session, user)
    await session.commit()
