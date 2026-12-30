from typing import Annotated

from fastapi import Depends, FastAPI
from scalar_fastapi import get_scalar_api_reference
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.attendance import router as attendance_router
from app.attendance_counts import router as attendance_counts_router
from app.auth import router as auth_router
from app.bookings import router as bookings_router
from app.class_types import router as class_types_router
from app.cron import router as cron_router
from app.db import get_session
from app.email_change import router as email_change_router
from app.groups import router as groups_router
from app.invites import router as invites_router
from app.legal import router as legal_router
from app.me import router as me_router
from app.members import router as members_router
from app.participants import router as participants_router
from app.password_reset import router as password_reset_router
from app.push_tokens import router as push_tokens_router
from app.report_queue import router as report_queue_router
from app.reports import router as reports_router
from app.series import router as series_router
from app.sessions import router as sessions_router
from app.staff import router as staff_router
from app.studios import router as studios_router
from app.tenant import router as tenant_router
from app.timeline import router as timeline_router

# The live site serves the web app at `/` and this API at `/api` (`vercel.json`), and the path arrives
# with that prefix still on it. With `root_path` every route answers both with and without the prefix.
app = FastAPI(title="Aretigo API", root_path="/api")
app.include_router(auth_router)  # getting a token: login
app.include_router(me_router)  # the logged-in user's own data
app.include_router(push_tokens_router)  # the phone's Expo push token
app.include_router(studios_router)  # opening a new studio, with its owner's account
app.include_router(tenant_router)  # the active studio's settings (enabled modules)
app.include_router(class_types_router)  # what a studio offers (BJJ, Pilates...)
app.include_router(groups_router)  # who the studio's people and classes are for (Kids, Adults...)
app.include_router(sessions_router)  # one occurrence of a class: when, and who teaches
app.include_router(cron_router)  # scheduled work, called by a timer with a secret
app.include_router(series_router)  # weekly rules that sessions are generated from
app.include_router(bookings_router)  # RSVPs, seats and the waitlist
app.include_router(attendance_router)  # who actually came
app.include_router(attendance_counts_router)  # how many planned, came and did not
app.include_router(reports_router)  # the coach's report on a session
app.include_router(report_queue_router)  # the classes whose report a coach can write
app.include_router(staff_router)  # who can teach: the owner's coach picker
app.include_router(invites_router)  # inviting people by email
app.include_router(legal_router)  # where the user agreement and privacy policy are
app.include_router(password_reset_router)  # forgotten passwords, by email
app.include_router(email_change_router)  # changing your own email, confirmed from the new address
app.include_router(members_router)  # who is in the studio, and their roles
app.include_router(participants_router)  # what the studio knows about a participant
app.include_router(timeline_router)  # a participant's history, class by class


@app.get("/health")
async def health(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, str]:
    await session.execute(text("SELECT 1"))
    return {"status": "ok"}


# An alternative docs page with a dark mode, next to Swagger (/docs) and ReDoc (/redoc).
# To remove: delete this route and `uv remove scalar-fastapi`.
@app.get("/scalar", include_in_schema=False)
async def scalar_docs():
    return get_scalar_api_reference(openapi_url=app.openapi_url, title=app.title, telemetry=False)
