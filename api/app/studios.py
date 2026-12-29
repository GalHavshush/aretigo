import re
import secrets
import unicodedata
import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, EmailStr, StringConstraints
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import TokenResponse, issue_refresh_token
from app.config import get_settings
from app.db import get_session
from app.groups import STARTER_GROUPS
from app.models import Group, Membership, Participant, Tenant, User
from app.password_rules import password_problem
from app.security import create_access_token, hash_password
from app.tenant import is_iana
from app.text import NoNul

router = APIRouter(prefix="/studios", tags=["studios"])

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100), NoNul]


class StudioIn(BaseModel):
    studio_name: Name
    timezone: str
    # The language of the studio's invite emails, and of the owner's own emails and notifications.
    locale: Literal["en", "he"]
    # The owner, who has no account yet.
    name: Name
    email: EmailStr
    password: str
    # The version of the user agreement and privacy policy (`GET /legal`) the owner agreed to; must be
    # the current one.
    legal_version: str


def slug_base(name: str) -> str:
    """ "Café Flow!" -> "cafe-flow". Empty when nothing of the name can be written in ASCII (Hebrew)."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-")


async def _insert_studio(session: AsyncSession, body: StudioIn) -> uuid.UUID:
    """The new studio's id. The database says whether a slug is free (nothing comes back when it is
    not), so two studios with one name at the same moment cannot collide."""
    base = slug_base(body.studio_name)
    slug = base or f"studio-{secrets.token_hex(3)}"
    while True:
        tenant_id = await session.scalar(
            insert(Tenant)
            .values(
                name=body.studio_name,
                slug=slug,
                timezone=body.timezone,
                default_locale=body.locale,
            )
            .on_conflict_do_nothing(index_elements=["slug"])
            .returning(Tenant.id)
        )
        if tenant_id is not None:
            return tenant_id
        slug = f"{base or 'studio'}-{secrets.token_hex(3)}"


# ponytail: anyone can call this, as often as they like, with an address they do not own. Fine for a
# demo; verify the email and limit it per visitor before the first real studio (docs/roadmap.md).
@router.post("", status_code=201)
async def create_studio(
    body: StudioIn, session: Annotated[AsyncSession, Depends(get_session)]
) -> TokenResponse:
    """Open a new studio and an account for its owner. No login; returns login tokens.

    The studio starts with one group and no optional modules; its slug is made from its name. The
    `legal_version` must be the current one (`422 legal_version_mismatch`), the `timezone` an IANA
    name (`422 invalid_timezone`) and the `password` must follow the password rules
    (`422 password_too_short`, `password_too_long`, `password_needs_lowercase`,
    `password_needs_uppercase`, `password_needs_digit`, `password_needs_symbol`). An email that
    already has an account is `409 email_taken`: opening a second studio is not possible yet.
    Everything is created together or not at all.
    """
    if body.legal_version != get_settings().legal_version:
        raise HTTPException(status_code=422, detail="legal_version_mismatch")
    if not is_iana(body.timezone):
        raise HTTPException(status_code=422, detail="invalid_timezone")
    if problem := password_problem(body.password):
        raise HTTPException(status_code=422, detail=problem)
    # In a thread: argon2 is deliberately slow and would block every other request.
    password_hash = await run_in_threadpool(hash_password, body.password)

    user_id = await session.scalar(
        insert(User)
        .values(
            email=body.email.strip().lower(),
            name=body.name,
            locale=body.locale,
            password_hash=password_hash,
        )
        .on_conflict_do_nothing(index_elements=["email"])
        .returning(User.id)
    )
    if user_id is None:
        raise HTTPException(status_code=409, detail="email_taken")
    tenant_id = await _insert_studio(session, body)
    group = Group(tenant_id=tenant_id, name=STARTER_GROUPS[body.locale])
    session.add(group)
    await session.flush()  # the participant needs the group's id
    # Membership and participant always come together, as when an invite is accepted.
    session.add_all(
        [
            Membership(
                tenant_id=tenant_id,
                user_id=user_id,
                role="owner",
                consented_at=datetime.now(UTC),
                consent_version=body.legal_version,
            ),
            Participant(tenant_id=tenant_id, user_id=user_id, name=body.name, group_id=group.id),
        ]
    )
    access_token = create_access_token(user_id)
    refresh_token = await issue_refresh_token(session, user_id)
    await session.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_token)
