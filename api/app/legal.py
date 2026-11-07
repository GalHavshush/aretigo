from fastapi import APIRouter
from pydantic import BaseModel

from app.config import get_settings

router = APIRouter(tags=["legal"])


class LegalOut(BaseModel):
    """The documents people agree to, and which version of them is current."""

    version: str
    terms_url: str
    privacy_url: str


@router.get("/legal")
async def legal() -> LegalOut:
    """Where the user agreement and the privacy policy are, and their current version. No login: the
    app shows the links on the invitation screen before anyone has an account, and in Settings after.
    The pages are hosted online (one source of truth); the app sends the version back to
    `POST /invites/accept` as `legal_version`."""
    settings = get_settings()
    return LegalOut(
        version=settings.legal_version,
        terms_url=settings.terms_url,
        privacy_url=settings.privacy_url,
    )
