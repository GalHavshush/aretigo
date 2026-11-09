from datetime import UTC, datetime
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, StringConstraints
from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session
from app.deps import CurrentUser
from app.models import PushToken

router = APIRouter(prefix="/me/push-tokens", tags=["push"])

# What Expo hands out: `ExponentPushToken[...]` (or the older `ExpoPushToken[...]`). Checked here so
# junk never reaches the table, and the sender never has to wonder.
ExpoToken = Annotated[str, StringConstraints(pattern=r"^Expo(nent)?PushToken\[[^\]\s]{1,200}\]$")]


class PushTokenIn(BaseModel):
    token: ExpoToken
    platform: Literal["ios", "android"]


class PushTokenRemove(BaseModel):
    token: ExpoToken


@router.put("", status_code=204)
async def register_push_token(
    body: PushTokenIn, user: CurrentUser, session: Annotated[AsyncSession, Depends(get_session)]
) -> Response:
    """Remember this phone's push token for the caller. The app calls it on every launch, so it is
    safe to repeat (always 204). A token another account held moves to the caller: the person
    holding the phone is the one who just logged in, and the old account must not keep receiving
    their notifications. Not tied to a studio: it works for people in several."""
    now = datetime.now(UTC)
    insert_ = insert(PushToken).values(
        user_id=user.id, token=body.token, platform=body.platform, last_seen_at=now
    )
    await session.execute(
        insert_.on_conflict_do_update(
            index_elements=["token"],
            set_={"user_id": user.id, "platform": body.platform, "last_seen_at": now},
        )
    )
    await session.commit()
    return Response(status_code=204)


@router.delete("", status_code=204)
async def remove_push_token(
    body: PushTokenRemove, user: CurrentUser, session: Annotated[AsyncSession, Depends(get_session)]
) -> Response:
    """Forget a token, only if it is the caller's (someone else's is left alone). 204 whether or not
    it was there, so the app can call it on logout without handling errors."""
    await session.execute(
        delete(PushToken).where(PushToken.token == body.token, PushToken.user_id == user.id)
    )
    await session.commit()
    return Response(status_code=204)
