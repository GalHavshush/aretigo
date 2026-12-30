# Aretigo

**Studio management for coach-led studios.** Aretigo brings scheduling, booking, attendance and coaching together. After a class the coach writes a report, can add a note about each person who came, and can share a note with the member it is about. Over time, the studio and the member build one history of their progress.

For phone and browser, in English and Hebrew. Built with FastAPI, PostgreSQL and Expo.

[![CI](https://github.com/GalHavshush/aretigo/actions/workflows/ci.yml/badge.svg)](https://github.com/GalHavshush/aretigo/actions/workflows/ci.yml)

**Try it, one click and no sign-up:** [as an owner](https://app.aretigo.com/?lang=en&demo=owner) · [as a coach](https://app.aretigo.com/?lang=en&demo=coach) · [as a member](https://app.aretigo.com/?lang=en&demo=member) · [the website](https://www.aretigo.com)

The demo is shared and starts fresh every night, so change anything you like. The first click can take a few seconds while the free servers wake up.

[The product](#the-product) · [Architecture](#architecture) · [Engineering decisions](#engineering-decisions) · [Testing](#testing) · [Deployment](#deployment-and-operations) · [Run locally](#run-locally)

https://github.com/user-attachments/assets/86b90666-043e-4377-a3c6-7df502af7a7d

| Owner: the week | Coach: the class report | Member: what was shared |
|---|---|---|
| <img src=".github/images/owner.png" width="260" alt="The owner's schedule: a week strip, today's two classes and tomorrow's"> | <img src=".github/images/coach.png" width="260" alt="A coach's class report: a summary and a private note for each attendee"> | <img src=".github/images/member.png" width="260" alt="The same class as a member sees it: the summary and the note shared with them"> |

## The product

- **Owners** run the studio: class types, weekly classes, groups, people and invitations. Their Home shows today's classes across all coaches, the week's attendance, and the classes that need attention, such as a full one with people waiting.
- **Coaches** see their own teaching day, take attendance, and write a report after a class, with private notes on the people who came. They can share a note with the member it is about, or write one outside a class.
- **Members** book a class or join its waiting list, check in, and follow their own timeline: the classes they came to, the summaries, and the notes shared with them.

One account can belong to several studios, with a different role in each. A studio chooses whether to use booking, with limited seats and a waiting list, or only to ask who is coming. What someone *planned* and what *happened* are kept apart, so "said going, did not come" stays visible.

The name joins *areté* (ἀρετή), the Ancient Greek idea of excellence and reaching one's full potential, with *go*, for movement and continuous progress.

## Architecture

A modular monolith: one FastAPI app, one PostgreSQL database, and one router per area (`sessions`, `bookings`, `attendance`, `reports`, `timeline`, ...). There is no message broker, cache or microservice, because nothing here needs one yet. One database also means that a booking, the waiting list it moves and the notification it causes are saved in a single transaction.

```mermaid
flowchart LR
    C["Expo app<br/>phone and browser"] -->|"Bearer token + X-Tenant-Id"| U["current_user<br/>verify the login"]
    U --> T["TenantCtx<br/>membership and role in this studio"]
    T --> R["require_role"]
    R --> H["Route handler"]
    H --> DB[(PostgreSQL)]
```

- **Access rules are in the route's signature.** Login, studio and role checks are FastAPI dependencies, so a route declares what it needs before any of its code runs.
- **The app and the API share one contract.** The app's TypeScript client is generated from the OpenAPI schema. A test fails when the saved schema is out of date, and the type check fails when the app no longer fits it.
- **One app for phone and browser.** The same Expo code runs on iOS, Android and the web, with right-to-left layout for Hebrew.

The [interactive wiki](https://aretigo-wiki.vercel.app) shows the screens, the data model and every request step by step, down to the source line.

**Stack:** Python 3.14, FastAPI, SQLAlchemy 2 (async), PostgreSQL, Alembic, Pydantic, argon2, JWT, pytest, ruff, uv. Expo / React Native, TypeScript, Jest. GitHub Actions, Vercel, Neon.

## Engineering decisions

### Booking the last seat

Two people booking the last seat could both succeed: both count the seats, both see one free, both insert. An `if` in application code cannot close that gap.

1. A test reproduced it first, using a barrier that holds both requests between the check and the write. It was committed as a strict expected failure, so the bug was documented in the suite ([#33](https://github.com/GalHavshush/aretigo/pull/33)).
2. The fix locks the session row (`SELECT ... FOR NO KEY UPDATE`) before counting, so the second request waits and then sees the committed result. The test flipped to passing ([#34](https://github.com/GalHavshush/aretigo/pull/34)).
3. The lock is *no key* on purpose: it makes bookings, capacity edits and cancellations take turns, but does not block an attendance insert that only references the row. A test checks that.
4. The mirror-image bug, two simultaneous cancellations leaving a seat empty while someone waits, has its own test.

Code: [`bookings.py`](api/app/bookings.py). Tests: [`test_booking_race.py`](api/tests/test_booking_race.py).

### Keeping studios apart

All studios share one schema, so one forgotten check could leak data. Several layers guard against that:

- **Request.** The studio comes from the `X-Tenant-Id` header, but the header is never trusted: `TenantCtx` checks that the caller is a member of that studio and uses *that* role.
- **Queries.** Lookups filter by the verified studio, or use ids already checked against it. A session, participant or class type from another studio gets the **same 404** as one that does not exist, so ids cannot be probed.
- **Database.** Composite foreign keys on `(tenant_id, id)` are a second line of defence: Postgres itself refuses an RSVP that links a participant and a session of different studios. A class's coach is the exception. It points at a user, and the API checks that they are staff of the studio.
- **Guardrail.** A test registry lists every studio-scoped route. A new route that is missing from it, or that lets in a member of another studio, fails CI.

Code: [`deps.py`](api/app/deps.py) (`tenant_ctx`), [`models.py`](api/app/models.py). Tests: [`test_tenant_isolation.py`](api/tests/test_tenant_isolation.py), [`test_same_studio_links.py`](api/tests/test_same_studio_links.py).

### Private notes stay private

Coaches only write honestly if they know who can read it.

- **Private by default.** A note is for staff only unless the coach shares it. In a class report, a note sent without the share flag is private, even if it was shared before.
- **Filtered in the query.** What a member must not see is never fetched, so a later bug in building the response cannot leak it.
- **One rule, one place.** "Which class summaries may a member read?" lives in one function, used by both the report and the timeline. A test checks that the two always agree.
- **No hints.** A class that has only a private note is left out of the member's timeline, since even an empty entry would reveal that the note exists.

Code: [`reports.py`](api/app/reports.py) (`member_visible_summaries`), [`timeline.py`](api/app/timeline.py). Tests: [`test_notes.py`](api/tests/test_notes.py), [`test_timeline.py`](api/tests/test_timeline.py).

### Weekly classes and clock changes

Times are stored in UTC, but "every Tuesday at 18:00" is a time on the studio's wall clock, and its UTC time moves twice a year. Adding seven days to a UTC timestamp would shift the class by an hour.

- A weekly class stores its **rule**: a weekday and a start time. Each date is combined with that start time in the studio's timezone first, and only then turned into UTC.
- A time the clocks skip lands an hour later. A time that happens twice uses the first one.
- Filling in the next four weeks is safe to repeat: a unique constraint on the class's place in the series means that a class someone moved or cancelled by hand is left alone.
- The API rejects timestamps without an offset instead of guessing a timezone.

Code: [`series.py`](api/app/series.py) (`occurrences`, `generate_sessions`). Tests: [`test_series_generation.py`](api/tests/test_series_generation.py), [`test_series_edit.py`](api/tests/test_series_edit.py).

### Login and refresh tokens

I built the login myself instead of using a hosted service, to learn how it works.

- Access tokens are JWTs that live 15 minutes. Refresh tokens are random strings, valid for 30 days and stored only as hashes.
- Every refresh **replaces** the token. If an old one is presented again, two parties may hold it, so every refresh token of that login is revoked. An access token already handed out still works until it expires, at most 15 minutes.
- Two honest requests refreshing at once would look like theft, so the app sends one refresh and lets the other requests wait for it.
- A row lock on the user makes a logout wait for a refresh in flight, so the replacement token cannot escape the logout.
- Passwords use argon2, in a thread pool so the slow hash does not block other requests. An unknown email and a wrong password get the same 401 and the same hashing work, so the answer does not reveal who has an account.

Code: [`auth.py`](api/app/auth.py) (`claim_refresh_token`, `revoke_family`), [`auth-fetch.ts`](app/src/auth/auth-fetch.ts). Tests: [`test_reuse_detection.py`](api/tests/test_reuse_detection.py), [`test_token_families.py`](api/tests/test_token_families.py), [`auth-fetch.test.ts`](app/src/auth/auth-fetch.test.ts).

### Notifications that match what was saved

When a seat frees up, the next person on the waiting list gets it and should hear about it. Sending inside the booking request is wrong both ways: the booking can still fail after the message went out, or the message can fail after the booking was saved.

- The message is written to an **outbox table in the same transaction** as the booking. If the booking is undone, so is the message.
- A separate scheduled call (`POST /cron/tick`) sends what is waiting, so a slow push service never slows down a booking. It makes at most five attempts per message.
- Two calls at once never pick the same message (`FOR UPDATE SKIP LOCKED`).
- The limit: a crash after sending and before saving that fact would send a message twice. For "you got the seat", twice is better than never.

The hosted demo has no timer calling that address, so it sends no push notifications.

Code: [`push.py`](api/app/push.py) (`queue_waitlist_promotions`, `send_pending`). Tests: [`test_push_outbox.py`](api/tests/test_push_outbox.py).

<details>
<summary><b>Two more: pagination and deleting an account</b></summary>

**Pagination that stays correct while data changes.** The timeline finds its place by `(starts_at, id)`, not by counting rows with `OFFSET`, so a class added while someone scrolls cannot shift the pages and repeat an item. The id breaks ties between classes at the same instant. Bookings, summaries and notes are fetched for the whole page at once, not once per class. Code: [`timeline.py`](api/app/timeline.py).

**Deleting an account without breaking the studio's records.** Deleting the user's row would break every report, note and RSVP that points at it, so the account is **anonymized in place**: the email, name and password are gone and every login ends at once. Notes *about* the person and their upcoming bookings are erased, and their seat goes to the next person waiting, in the same transaction. Class reports and past attendance stay, without a name. Code: [`deletion.py`](api/app/deletion.py).

</details>

## Testing

The API has more than 1,100 tests, which run in CI against a real Postgres. Only email and push delivery are replaced by stand-ins. The app has about 400 Jest tests for its rules, and CI also type-checks it and builds its browser version.

- **Fast tests roll back.** Each runs in a transaction that is undone, so tests are quick and do not affect each other.
- **Concurrency tests really commit.** Tests about locks and races use separate connections and real commits. A barrier holds requests at the exact moment under test, and a helper proves that a request is *waiting on a lock*, instead of hoping for timing.
- **Migrations** are tested up, down and up again.
- **Breaking it on purpose.** For each feature the code is broken in several ways by hand, and each break must fail a test. One that survives points to a missing test; an off-by-one in the pagination was found this way.
- **Real requests.** About 300 `curl` requests against a throwaway database found a 500 on NUL characters, members who could change their attendance long after a class, and duplicate class names. All three are fixed and tested.

## Deployment and operations

The app runs at [app.aretigo.com](https://app.aretigo.com) on Vercel and Neon, all on free plans. One Vercel project serves the web app at `/` and the API at `/api`, so the browser needs no CORS. Staging and production are separate, each with its own database, secrets and test inbox.

A merge to `master` deploys by itself, once the tests pass:

1. **Staging:** run the migrations, upload the new version without visitors, then check its page, its API and a real login. Only then does the staging address move to it.
2. **Production:** wait for my approval, then do the same.

A failed step stops everything after it, and the public address stays on the old version. Migrations run while the old version is still serving, so a migration only adds, and removing a column comes in a later merge. That also keeps the previous version working after a rollback.

Every night a job wipes the public demo, fills it with classes around today, and checks that its login works.

<details>
<summary><b>Rollback, secrets and the demo reset</b></summary>

**Rollback** moves the code back, not the database:
```bash
npx vercel ls aretigo-app --environment production   # the versions Vercel kept
npx vercel rollback <deployment-url>                 # production goes back to that one in seconds; the next approved deploy moves it forward again
```

**Approvals.** Approve only the newest run: an older one would bring its older code back.

**Secrets.** Each GitHub environment (`staging`, `production`) accepts only `master` and holds three: `VERCEL_TOKEN` (limited to this project), `VERCEL_BYPASS` (opens addresses that ask for a Vercel login) and `DATABASE_URL` (the direct address, not the pooled one).

**Demo logins** are shared, so the emails in `DEMO_ACCOUNTS` (a JSON list, empty everywhere else) cannot change their password, email or role, be deleted, or leave a studio: the API answers `403 demo_account`.

**Demo reset** (`.github/workflows/reset-demo.yml`, 01:17 UTC) takes under a minute and signs everyone out. By hand: Actions → Reset the demo → Run workflow, or `gh workflow run reset-demo.yml`. It needs the repository secret `DEMO_DATABASE_URL`.

</details>

## About this project

I built Aretigo as a learning project, to take one product all the way: the data model, the API, the phone and web app, the tests, the deployment and the demo.

I worked from a written roadmap, one small step and one pull request at a time, with Claude Code as a pair programmer. Every step was planned first, then reviewed and merged by me.

**What comes next.** The product is finished as a demo. Before a real studio could use it, it would need:

- its own environment on paid plans that do not sleep, with the timer that sends notifications
- a real email provider, and a limit on password-reset requests
- daily backups, with a restore actually tried
- a check of a new studio owner's email
- the app in the App Store and Google Play

Payments, chat and belt ranks are left out on purpose: each is a project of its own.

## Run locally

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js](https://nodejs.org/) 24+ and [Docker](https://www.docker.com/products/docker-desktop/). Start both terminals at the repository root.

**Terminal 1: the database and the API**
```bash
docker compose up -d
cd api
cp .env.example .env
uv sync
uv run alembic upgrade head
uv run python -m app.seed
uv run fastapi dev
```

**Terminal 2: the app in the browser**
```bash
cd app
npm ci
npm run web:build
npm run web:serve
```

Open http://localhost:8090 and sign in as `owner@example.com`, `coach@example.com` or `member@example.com`, with the password `change-me-pilot`. The API's own docs are at http://localhost:8000/docs, and the emails it sends land at http://localhost:8025.

<details>
<summary><b>Other commands: tests, phone, database</b></summary>

In `api/`:
```bash
uv run pytest                   # the tests (the database must be up)
uv run ruff check               # lint
uv run alembic current          # which revision the database is at
uv run alembic downgrade base   # undo all migrations; this deletes the data
```

In `app/`:
```bash
npx expo start           # the phone app: i = iOS simulator, or scan the QR code with a phone
npm test                 # the Jest tests
npm run typecheck        # tsc --noEmit
npm run gen:api          # after changing an API route or field: refresh openapi.json and the generated types
```
For a real phone, copy `.env.example` to `.env` and set the API's address there.

At the root, `docker compose down` stops the database, and adding `-v` also deletes its data.

</details>

### Project structure

```
api/app/             the API: one file per area, plus models.py (tables) and deps.py (login, studio and role checks)
api/migrations/      the Alembic migrations
api/scripts/         fills the public demo
api/tests/           the API's tests
app/src/app/         the app's screens (expo-router: one file is one route)
app/src/             the rest of the app: login, API client, components, schedule rules, translations, theme
.github/workflows/   CI, the deploy, and the nightly demo reset
docker-compose.yml   a local Postgres and a test inbox
vercel.json          the hosted version: the web app at /, the API at /api
```
