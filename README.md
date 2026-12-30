# Aretigo

**Studio management for coach-led studios: scheduling, booking, attendance and shared coaching notes.** A multi-tenant FastAPI and PostgreSQL backend with an Expo app for phone and browser, in English and Hebrew.

[![CI](https://github.com/GalHavshush/aretigo/actions/workflows/ci.yml/badge.svg)](https://github.com/GalHavshush/aretigo/actions/workflows/ci.yml)

**Try it, one click and no sign-up:** [as an owner](https://app.aretigo.com/?lang=en&demo=owner) · [as a coach](https://app.aretigo.com/?lang=en&demo=coach) · [as a member](https://app.aretigo.com/?lang=en&demo=member) · [the website](https://www.aretigo.com)

The demo is shared and starts fresh every night, so change anything you like. The first click can take a few seconds while the free servers wake up.

https://github.com/user-attachments/assets/86b90666-043e-4377-a3c6-7df502af7a7d

| Owner: the week | Coach: the class report | Member: what was shared |
|---|---|---|
| <img src=".github/images/owner.png" width="260" alt="The owner's schedule: a week strip, today's two classes and tomorrow's"> | <img src=".github/images/coach.png" width="260" alt="A coach's class report: a summary and a private note for each attendee"> | <img src=".github/images/member.png" width="260" alt="The same class as a member sees it: the summary and the note shared with them"> |

## The idea

Most studio software is built around bookings and payments. This project is built around a different idea: **coaches build a shared history of each participant**. After a class the coach files a report, with a private note per attendee, and can share a note with the person it is about. Over time the studio, and the member, build on one record instead of scattered memories and chat messages.

The name joins *areté* (ἀρετή), the Ancient Greek idea of excellence and reaching one's full potential, with *go*, for movement and continuous progress.

It is a learning project, built step by step from a written roadmap, with Claude Code as a pair programmer. Every step is planned first, then reviewed and merged by me, and the design decisions below are the part I care most about.

**Stack:** Python 3.14, FastAPI, SQLAlchemy 2 (async), PostgreSQL, Alembic, Pydantic, argon2, JWT, pytest, ruff, uv. The app is Expo / React Native with TypeScript, using a client generated from the OpenAPI schema. GitHub Actions deploys it to Vercel and Neon.

## Five decisions worth asking about

### 1. One studio can never see another's data

All studios share one schema; every tenant-owned row carries a `tenant_id`.

- **Request layer.** The studio comes from the `X-Tenant-Id` header, but the header is never trusted: `TenantCtx` verifies that the caller has a membership in that studio and uses *that* role. The studio is never read from a request body.
- **Query layer.** Every query filters by the verified tenant. A session, participant or class type from another studio gets the **same 404** as one that does not exist, so ids cannot be probed.
- **Database layer.** Cross-studio links are impossible even if application code is wrong: parent tables expose `UNIQUE (tenant_id, id)` and child tables reference the pair with composite foreign keys, so Postgres itself refuses an RSVP in studio A that points at a session in studio B.
- **Guardrail.** A test registry lists every tenant-scoped route. A new route that is not registered, or that does not reject a member of another studio, fails CI.

Code: [`deps.py`](api/app/deps.py) (`tenant_ctx`), [`models.py`](api/app/models.py). Tests: [`test_tenant_isolation.py`](api/tests/test_tenant_isolation.py), [`test_same_studio_links.py`](api/tests/test_same_studio_links.py).

### 2. A stolen login is noticed

- Access tokens are JWTs that live 15 minutes. Refresh tokens are opaque random strings, valid 30 days, and stored only as hashes.
- Every refresh **rotates** the token. Presenting an already-used token means it was probably stolen, so the whole token family is revoked and both the thief and the owner must log in again.
- Concurrent refreshes of one account could each pass the check and fork a family, so a row lock on the user serializes them (tested with real concurrent transactions).
- Passwords use argon2, run in a thread pool so the deliberately slow hash does not block the event loop. Unknown email, wrong password and no password all return the identical 401, and a dummy hash is verified for unknown emails so response time does not reveal which emails exist.

Code: [`auth.py`](api/app/auth.py) (`claim_refresh_token`, `revoke_family`). Tests: [`test_reuse_detection.py`](api/tests/test_reuse_detection.py), [`test_token_families.py`](api/tests/test_token_families.py).

### 3. Two people, one last seat

Two people booking the last seat could both succeed: both count the seats, both see one free, both insert. No `if` in application code can close that gap.

1. A test reproduced it deterministically using a barrier that holds both requests between the check and the write. It was committed as a strict expected-failure, so the bug was documented in the suite.
2. The fix locks the session row (`SELECT ... FOR NO KEY UPDATE`) before counting, so the second request waits and then sees the committed result. The test flipped to passing.
3. The lock is *no key* on purpose: it excludes other changers (RSVPs, capacity edits, cancellation) but not plain attendance inserts that merely reference the row through a foreign key. A test checks that attendance is not blocked while a booking holds the lock.
4. The mirror-image bug, two simultaneous cancellations leaving a seat empty while someone waits, has its own test.

Code: [`bookings.py`](api/app/bookings.py). Tests: [`test_booking_race.py`](api/tests/test_booking_race.py).

### 4. A weekly class at 18:00 stays at 18:00 when the clocks change

Times are stored in UTC, but "every Tuesday at 18:00" is a time on the studio's wall clock, and its UTC time moves twice a year. Adding seven days to a UTC timestamp would shift the class by an hour.

- A weekly class stores its **rule**: a weekday and a start time. Each date is combined with that start time in the studio's timezone first, and only then turned into UTC.
- A time the clocks skip lands an hour later. A time that happens twice uses the first one.
- Filling in the next four weeks is safe to repeat: a unique constraint on the class's place in the series means that a class someone moved or cancelled by hand is left alone.
- The API rejects timestamps without an offset instead of guessing a timezone.

Code: [`series.py`](api/app/series.py) (`occurrences`, `generate_sessions`). Tests: [`test_series_generation.py`](api/tests/test_series_generation.py), [`test_series_edit.py`](api/tests/test_series_edit.py).

### 5. A notification is saved together with the booking, or not at all

When a seat frees up, the next person on the waitlist gets it and should hear about it. Sending inside the booking request is wrong both ways: the booking can still fail after the message went out, or the message can fail after the booking was saved.

- The message is written to an **outbox table in the same transaction** as the booking. If the booking is undone, so is the message.
- A separate scheduled call (`POST /cron/tick`) sends what is waiting, so a slow push service never slows down a booking. A failed send is tried again, up to five times.
- Two calls at once never pick the same message (`FOR UPDATE SKIP LOCKED`).
- The limit: a crash after sending and before saving that fact would send a message twice. For "you got the seat", twice is better than never.

The hosted demo has no timer calling that address, so it sends no push notifications.

Code: [`push.py`](api/app/push.py) (`queue_waitlist_promotions`, `send_pending`). Tests: [`test_push_outbox.py`](api/tests/test_push_outbox.py).

<details>
<summary><b>More decisions: privacy, pagination, deleting an account, optional features</b></summary>

### Privacy is a design input, not a filter at the end

- **Fail private.** A note is staff-only unless explicitly shared, and re-saving a note without the flag makes it private again. An unknown role gets the member view.
- **Filter in the query.** What a member must not see is never fetched, so a later bug in serialization cannot leak it.
- **One rule, one place.** "Which class summaries may a member read?" lives in a single function used by the report endpoint and the timeline, with a test that the two always agree.
- **No side channels.** On a member's timeline a class that has only a private note is omitted entirely, since even an empty entry would reveal that such a note exists. A member asking for someone else's participant gets the same 404 as for an id that does not exist.
- Free-text fields reject NUL characters at the edge, because Postgres cannot store them and the client would otherwise get a 500.

### Pagination that stays correct while data changes

The timeline uses **keyset pagination** on `(starts_at, id)`, not `OFFSET`. A class added while someone scrolls cannot shift the pages and repeat an item, and page 50 costs the same as page 1. The id is a tie-breaker (tested with five classes at the same instant), and the query fetches one extra row to know whether a next page exists. Each page costs four queries however long it is, so there is no N+1.

### Deleting an account without breaking the studio's records

Deleting a user outright would break every report, note and RSVP that points at them. Instead the account is **anonymized in place**: same id, so foreign keys keep working, but the email becomes `deleted-<id>@deleted.invalid`, the name and password are gone and all sessions are revoked immediately. Notes *about* the person and their upcoming bookings are erased (their seat goes to the next person on the waitlist, in the same transaction). Class reports, past attendance and authored records are kept without a name. The whole policy lives in one file, `app/deletion.py`, so it can change in one place if legal advice differs.

### Optional features per studio

Studios switch capabilities on through a `modules` list (for example `booking`). A dependency, `require_module`, guards the routes, so a studio that never enabled booking cannot be affected by seat limits, and new modules do not touch the core.

</details>

## Architecture

The [interactive wiki](https://aretigo-wiki.vercel.app) shows the screens, the data model and every request step by step, down to the source line.

```mermaid
flowchart LR
    C[Client] -->|"Bearer token + X-Tenant-Id"| U[current_user<br/>verify JWT]
    U --> T[TenantCtx<br/>membership and role]
    T --> R[require_role / require_module]
    R --> H[Route handler]
    H -->|"every query filtered by tenant_id"| DB[(PostgreSQL)]
```

A modular monolith: one FastAPI app, one Postgres database, one router per area (`sessions`, `bookings`, `attendance`, `reports`, `participants`, `timeline`, ...). No queues, caches or microservices, because nothing here needs them yet. Authentication, tenant resolution and role checks are FastAPI dependencies, so a route declares what it requires in its signature and cannot forget to check.

## How it is tested

The API has more than 1,100 tests and runs in CI against a real Postgres, never mocks. The app has about 400 Jest tests for its pure rules, and CI also type-checks it and builds its browser version.

- **Fast tests roll back.** Each test runs in a transaction that is rolled back, so tests are isolated and quick.
- **Concurrency tests really commit.** The few tests about locks and races use separate connections and real commits.
- **Races are made deterministic.** A barrier holds requests at the exact interleaving under test instead of hoping for timing, and a helper proves a request is *waiting on a lock* rather than sleeping.
- **Mutation checks by hand.** For each feature the code is deliberately broken in several ways; every mutation must fail a test, and mutations that survive revealed missing tests (an off-by-one in pagination was found this way).
- **Manual end-to-end runs.** Before milestones close, the API is exercised with hundreds of real `curl` requests against a throwaway database. That run found the NUL-character 500, an attendance loophole, and duplicate class names, all since fixed with tests.
- Migrations are tested up, down and up again, and `alembic check` confirms models and migrations agree.

## Everything else

<details>
<summary><b>What it does today</b></summary>

- **Studios and roles.** One account can belong to several studios with a role in each (owner, coach, member). Roles are cumulative.
- **Schedule.** Class types, sessions, cancellations, archiving, UTC storage with timezone-aware input only.
- **Attendance, kept apart from plans.** An RSVP is what someone *plans* to do. Attendance is what *happened*. They are separate records and separate endpoints.
- **Booking module.** A studio can switch on capacity limits with a waitlist that promotes people automatically.
- **Class reports and participant notes.** Coaches write a report with notes per attendee, saved atomically. A note can be shared with the member it is about.
- **Participant timeline.** One entry per class (booking, attendance, summary, notes), newest first, cursor-paginated.
- **Notes outside a class.** A coach or owner can also write a note about a member at any time, private until shared. A coach edits only their own notes, an owner any; the notes written in a class report stay the report's.
- **Studio settings.** An owner edits the studio's name and timezone, switches booking on or off (refused while booking classes are coming up) and chooses whether every member, or only those who attended, may read a class's summary. Each setting has a "?" that explains it.
- **The mobile app.** Schedule, booking, attendance, class reports, timelines, weekly classes, groups, people and invitations, and the studio settings, for owners, coaches and members.
- **Account deletion.** Anonymizes the account and erases what is about the person, while keeping the studio's own class history. Required by App Store and Google Play.

The API is documented interactively at `/docs`, `/redoc` and `/scalar` when the server runs.

</details>

<details>
<summary><b>Run it yourself</b></summary>

### Requirements
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (`brew install uv`)
- [Node.js](https://nodejs.org/) 24+ (for the app in `app/`)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (runs the local Postgres)

### Database (run at the repo root)
```bash
docker compose up -d   # start Postgres on 127.0.0.1:5434 (data kept in a volume) and Mailpit (inbox at http://localhost:8025)
docker compose down    # stop it (add -v to also delete the data)
```

### API (run inside `api/`)
```bash
cp .env.example .env # first time only: DATABASE_URL, JWT_SECRET and CRON_SECRET (the app won't start without them)
uv sync              # create .venv and install dependencies
uv run fastapi dev   # run the server at http://localhost:8000 (API docs: /docs Swagger, /redoc, /scalar with dark mode)
uv run pytest        # run tests (the database must be up)
uv run ruff check    # lint
uv run alembic upgrade head     # apply all migrations
uv run alembic downgrade base  # undo all migrations
uv run alembic current          # which revision the database is at
uv run python -m app.seed      # create the pilot studio + owner, coach, member, and a demo second studio (safe to re-run)
```

### App (run inside `app/`)
```bash
npm install              # first time
npx expo start           # dev server; i = iOS simulator, or scan the QR code with Expo Go on a phone
npm run web:build        # the browser version, into dist/ (also runs in CI)
npm run web:serve        # opens that build at http://localhost:8090 (the API must be running on port 8000)
npm run typecheck        # tsc --noEmit (also runs in CI)
npm test                 # Jest (jest-expo): the token-refresh logic (also runs in CI)
npm run gen:api          # after changing an API route or field: refresh openapi.json and the generated types
cp .env.example .env     # the API address; restart expo after changing it
```

### CI
GitHub Actions (`.github/workflows/ci.yml`) runs two jobs on every push and pull request: the API job (`ruff check` and `pytest` against a Postgres service container) and the app job (`npm ci`, `tsc --noEmit`, which also checks the typed API client, `npm test`, and `npm run web:build`). A test in the API suite fails if `app/openapi.json` is out of date.

</details>

<details>
<summary><b>Hosting and deploys</b></summary>

One Vercel project serves the web app at `/` and the API at `/api`, so the browser needs no CORS. Staging and production are separate environments, each with its own Neon Postgres, secrets and test inbox. Everything runs on free plans.

A merge to `master` deploys by itself (`.github/workflows/deploy.yml`, called by `ci.yml` once its two jobs pass):

1. **Staging** ([aretigo-staging.vercel.app](https://aretigo-staging.vercel.app), only for the project's Vercel account): run the migrations, upload the new version, check its page, its API and a login on its own address, then point the staging address at it.
2. **Production** ([app.aretigo.com](https://app.aretigo.com)): waits for an approval on the run's page in Actions, then does the same. Approve only the newest run: an older one would bring its older code back.

A failed step stops everything after it, and the public address stays where it was. The migrations run while the old version is still serving, so a migration only adds; removing a column or table comes in a later merge. That also keeps the previous version working after a rollback, which moves the code back but not the database:
```bash
npx vercel ls aretigo-app --environment production   # the versions Vercel kept
npx vercel rollback <deployment-url>                 # production goes back to that one in seconds; the next approved deploy moves it forward again
```
Each GitHub environment (`staging`, `production`) accepts only `master` and holds three secrets: `VERCEL_TOKEN` (limited to this project), `VERCEL_BYPASS` (opens addresses that ask for a Vercel login) and `DATABASE_URL` (the direct address, not the pooled one).

The demo logins are shared, so the emails in `DEMO_ACCOUNTS` (a JSON list, empty everywhere else) cannot change their password or email, be deleted, change role, or leave or be removed from a studio: the API answers `403 demo_account`.

Every night (01:17 UTC) `.github/workflows/reset-demo.yml` wipes the production demo and fills it again with classes around today, which takes under a minute and signs everyone out. To do it by hand: Actions → Reset the demo → Run workflow, or `gh workflow run reset-demo.yml`. It needs the repository secret `DEMO_DATABASE_URL` (the direct address of production's `aretigo_showcase`).

</details>

<details>
<summary><b>Project structure</b></summary>

```
.github/workflows/ci.yml     CI: ruff + pytest for the API; tsc, Jest and the web build for the app, on every push and pull request
.github/workflows/deploy.yml puts staging, then (after an approval) production, on the merged commit; called by ci.yml
.github/workflows/reset-demo.yml  wipes the production demo and fills it again: every night, or by hand
.github/images/              the screenshots in this README
docker-compose.yml           local Postgres (port 5434) and Mailpit, a fake mail server (SMTP 1025, inbox at http://localhost:8025)
vercel.json                  the hosted version: the web app at /, the API at /api, in Frankfurt
.vercelignore                what a deploy may upload: only app/ and api/, never secrets or phone builds
app/                         Expo (React Native, TypeScript) client
├── src/app/                 screens (expo-router: one file = one route): _layout (providers, routes guarded by login, studio and role, and the crash screen), profile (your name, email and password), studio (the owner's studio name, timezone and booking switch), confirm-email (confirm a new email from the aretigo:// link mailed to it), login, forgot-password and reset-password (ask for a link; choose a new password from the emailed aretigo:// link), create-studio (opens a new studio with its owner, and signs them in), invite (join a studio from the emailed aretigo://invite link), select-studio (shown when no studio is chosen), (tabs)/ (the main places under a floating tab bar: home (the first page by role: a member's answers, next classes and latest coach note; a coach's next class with who is coming, the rest of today and the reports to write), index (the schedule), reports (staff: the reports to write and the written ones), timeline ("My classes": this month in two numbers, then your upcoming and past classes; for anyone with a participant) and settings (the user card, the studio's lists with counts, appearance, language, week start and the way out)), session/[id] (one session: plans, edit, cancel, delete, and a link to its weekly class), session/new (create a class: type, day, time, length, seats; an owner can switch on "Repeat every week" to make a weekly class, with an optional end date from a date picker), session/edit/[id] (edit a class: day, time, length, seats, preview), session/report/[id] (the class report form), session/summary/[id] (a finished class as its member sees it: the summary and the notes shared with them), groups/index (an owner's list of the studio's groups; a sheet adds, renames and deletes one), class-types/index and class-types/[id] (an owner's list of class types as list rows with how people join and how many weekly classes use each, an Archived group with Restore, and the form to create, rename, describe ("What members see"), colour or archive one), series/index (an owner's list of weekly classes: class, day and time, coach, dates, and the button that opens New class with Repeat every week on), series/[id] (one weekly class: its rule, the classes coming up with who is going, fill the next 4 weeks, end, delete) and series/edit/[id] (change its coach, start time, length and seats, with a live "What changes" box that says how many coming classes follow and which stay), timeline/[id] (someone else's history, above the tabs) and people (the studio's members with their roles, for owners and coaches; a tap opens a timeline; reached from a People row in Settings; a search box once there are five or more people; for an owner a tap opens a sheet to change the role, open the timeline or remove the person, and a + opens the invite sheet)
├── public/index.html        the page around the browser version: the app is a 480 px column in the middle of a wide window
├── scripts/serve-web.mjs    serves the browser build at http://localhost:8090 and passes /api on to the API on port 8000
├── src/                     small pieces every folder uses, with a `.web` file where a browser needs something else: storage.ts (the login and the preferences: secure storage on a phone; in a browser, sessionStorage and localStorage), confirm.ts (asks a yes/no question: the native alert, or a `<dialog>`), both Jest-tested for the browser, and go-back.ts (back, or Home when nothing is behind)
├── src/settings/            rows.ts (what the Settings rows say: the language line and the studio counts), with a Jest test
├── src/studio/              monogram.ts (the studio's initials for its placeholder logo) and details.ts (the Studio details screen's rules: refusals as messages, booking on or off, the timezone list), each with a Jest test
├── src/theme/               fonts.ts (Heebo in place of Figtree and Barlow Condensed when the language is Hebrew), tokens.ts (colours for light and dark, spacing, type), use-theme.ts (the colours for the saved choice, or for the device's light/dark setting), preference.ts and use-preference.tsx (the saved System/Light/Dark choice and the provider that applies it), with Jest tests (every text and background pair is readable; the stored choice is parsed safely; the Hebrew font mapping)
├── src/i18n/                en.ts (every sentence the app shows, by key), he.ts (the Hebrew ones, a core set so far), direction.ts (switches left-to-right / right-to-left and restarts the app, or reloads the page in a browser), translate.ts (the translator: lookup, English fallback, {holes}, singular/plural), language.ts and use-language.tsx (the saved System/English/Hebrew choice and the provider), with Jest tests (every language has every key, no key is unused, fallback)
├── src/components/          shared pieces: screen.tsx (Screen, Hero, Sheet), chevron.tsx (the drawn arrow that points the way reading goes), text.tsx, button.tsx, text-field.tsx, pill.tsx, logo.tsx, tile.tsx, row.tsx, back-button.tsx, class-pass.tsx (the top of the class page: start time, length, coach and a seat bar), needs-answer-card.tsx (the member's "Needs your answer" card on Home), group-sheet.tsx (the sheet that adds, renames or deletes a group), profile-sheet.tsx (the shared sheet behind changing your password and your email: fields, the server's refusal in words, a closing note), add-walk-in-sheet.tsx (adds someone without an account: name, optional email, group), walk-in-sheet.tsx (an owner fills in a walk-in's email and invites them), push-explainer-sheet.tsx (the sheet that explains notifications before the OS asks), invite-sheet.tsx (the owner's sheet that invites an email as owner, coach or member, into a group), checkbox.tsx (a tick box with its label), legal-consent.tsx (that tick box with links to the two documents, for the invite and create-studio screens), person-sheet.tsx (the owner's sheet for one person: role chips, open timeline, and a remove confirmation that says what goes), group-pills.tsx (one pill per group a class is for) and class-groups.tsx (those pills for the class page), group-filter.tsx (the All / group chips staff use to filter the schedule), home-section.tsx (a Home block with a title row that opens and closes it), member-sections.tsx (the member's three Home sections: needs your answer, your next classes, from your coaches; also the lower layer of a coach's Home), owner-sections.tsx (the owner's layer of Home: the studio today, needs attention, the week in numbers, attendance, coaches and reports), first-steps.tsx (what a studio with nothing in it needs next: a class type, then a class), home-cards.tsx (a coming class, a coach note and the coach's next-up card on Home), home-header.tsx (the studio and a greeting at the top of Home), coach-today.tsx (the coach's Home; the owner's too, under the owner's layer, with a row that opens People), studio-badge.tsx (the studio's monogram, name and your role above the title of the main screens), tab-bar.tsx (the flat bar), page-header.tsx (the plain header: back button and title), week-strip.tsx and today-card.tsx (the schedule's week strip and Today card, with each class's edge in its type's colour), delete-account-sheet.tsx, class-staff.tsx (what staff see of a class: the counts, the Going / Maybe / Waiting lists and the roll call), roll-call-row.tsx (a person with a tick), add-attendee-sheet.tsx, timeline-card.tsx, timeline-view.tsx (someone else's history), my-classes-view.tsx (your own "My classes" tab), my-notes-card.tsx ("From your coaches": the notes shared with you outside a class), class-list.tsx (a card of dated class rows), segmented.tsx (the Upcoming / Past switch), choice-chip.tsx and stepper.tsx (a chip and a +/- number for the class forms), notes-card.tsx and standalone-note-sheet.tsx (the Notes card on someone's timeline, and the sheet that writes, edits, shares or deletes a note outside a class), list-group.tsx (ListGroup and ListRow: the grouped list rows of Settings, a row can carry a round "?" button), help-sheet.tsx (the bottom sheet a "?" opens: a title, an explanation and "Got it"), switch.tsx (the on/off switch, the same on every platform), directed.tsx (a box that keeps its own reading direction, for a time or the English slogan in Hebrew), crash-screen.tsx (shown when drawing a screen fails), choice-sheet.tsx (a few choices in a sheet from the bottom), colour-picker.tsx (ColourDot for a class type's colour on a list row, ColourPicker for the form), until-row.tsx (the "Until" date of a new weekly class: a row and a date picker) and date-picker.tsx (the native picker, or a date field in a browser), session-fields.tsx (the coach picker for owners and the day, time, length and seats fields shared by the new-class and edit-class forms), class-row.tsx (a class in one line with a tag: the report queue uses it) and reports-to-write.tsx (the staff's classes to write or written, as a short list on Home or the Reports tab), attendee-row.tsx (an attendee of the report in one line: initials, name and Shared / Staff / Add note), note-sheet.tsx (one attendee's note, share switch and remove, as a sheet) and report-field.tsx (a report field that starts as a "+ label" line), class-actions-sheet.tsx (the "⋯" button and its menu of what staff can do with a class), series-card.tsx (the owner's "one week of Every Tuesday" card on Edit class)
├── src/push/                push notifications: logic.ts (what to do given the permission, Jest-tested), register.ts (get the Expo token and send it to the API, or forget it; Jest-tested), device.ts (the expo-notifications and secure-storage calls) and push-prompt.tsx (asks once with our own sheet, then the OS prompt, and registers the phone while signed in), route.ts (where a tapped notification leads, Jest-tested), answers.ts (the Going / Maybe / Not going buttons and what each answers, Jest-tested) and use-notification-tap.ts (opens that screen when a notification is tapped, sending the answer first when a button was pressed), switch.ts (what the Settings Notifications switch shows and does given the OS permission, Jest-tested) and use-push-switch.ts (the hook behind that switch); the `.web` files switch push off in a browser
├── src/auth/                role.ts (a role as a word, Jest-tested), tokens.ts (secure storage of the two tokens), tenant-id.ts (the studio chosen last time), entry.ts (where a signed-in person with no studio belongs: the chooser, unless a link with a token is open, Jest-tested), password.ts (the reset screens' rules: can it be sent, the server's refusals as messages, Jest-tested) and password-reset.ts (requests the link and sends the new password), use-legal.ts (where the user agreement and privacy policy are, from GET /legal), invite-accept.ts (the invite screen's rules: can it be sent, the server's refusals as messages, Jest-tested) and invite-link.ts (previews and accepts an invitation), create-studio.ts (the create-a-studio form's rules and call: can it be sent, the server's refusals as messages, Jest-tested), session.tsx (sign-in, studio state, leaving a studio and account deletion: provider and useSession), demo.ts (which shared demo login a button of the website asks for, web only, Jest-tested), delete-account.ts (what deleting an account can end in, Jest-tested), profile.ts (the Profile screen's rules: can a name, a password or an email be sent, the server's refusals as messages, Jest-tested) and email-change.ts (asks for the link to the new address), leave-studio.ts (what leaving a studio can end in, Jest-tested), auth-fetch.ts (adds the token and X-Tenant-Id, refreshes the token on a 401) with its Jest tests
├── src/schedule/            notes.ts and use-standalone-notes.ts (the notes written outside a class: filter, who may change one, and the hook that talks to the server), use-my-notes.ts (the same notes read-only, for the person they are about), time.ts (start of day and of the week, day keys, and times in the studio's timezone, including studio time to an instant; Jest-tested), new-session.ts (the new-class form's rules: day choices, times, seats, request bodies for a class and for a weekly class, error messages; Jest-tested) and use-new-session.ts (loads the class types and creates the class), use-new-series.ts (creates a weekly class), series-actions.ts (the weekly-class screen's rules: the edit form's prefill and only-what-changed body, the "What changes" text, answers and messages; Jest-tested) and use-series-actions.ts (edit, add weeks, end and delete a weekly class), use-staff.ts (an owner's list of who can teach), series.ts (how a weekly class is worded: the list's weekday groups, the page's rule rows and coming-up rows, name fallbacks; Jest-tested), use-series.ts (loads the series with the class types and staff that name them) and use-series-sessions.ts (loads the classes coming up of one weekly class), class-types.ts (the class-type screens' rules: active and archived, the list rows' wording, which modes are offered, only-what-changed body, error messages; Jest-tested) and use-class-types.ts (loads the types, archived too, and creates, renames, archives and restores), edit-session.ts (the edit-class form's rules: prefill from the class, only-what-changed patch, who may change, error messages; Jest-tested), week.ts (the week strip's days and range, and which of today's classes are done or next; Jest-tested), week-start.ts and use-week-start.tsx (the "week starts on Monday" choice, kept on the phone; Jest-tested), use-schedule.ts (loads the week we are in and grows a week at a time both ways), use-session.ts (loads one session; sends the RSVP, attendance, edit and cancel), plan.ts (RSVP labels, seats text and confirmation messages; Jest-tested), roll-call.ts and use-roll-call.ts (the class roll call: the lists, walk-ins and the marked count, Jest-tested, and loading who is coming and who came, with a tick that saves at once and is taken back if refused), report.ts (the report form's rules: payload, notes per attendee, adding and removing attendees, can-save, dirty, error messages; Jest-tested) and use-report.ts (loads and saves the report, marks someone as having come), use-participant-search.ts and latest.ts (the studio-wide name search, and the "is this still the newest request?" check, Jest-tested), timeline.ts (a timeline's status, page merge, note labels and "reports about you" of last week; Jest-tested) and use-timeline.ts (loads a person's timeline a page at a time), report-queue.ts (a week's window for the report queue, and unwritten-first order; Jest-tested) and use-report-queue.ts (loads the queue a week at a time), attendance.ts (the "did you come?" window and messages; Jest-tested), people.ts and use-people.ts (the People screen's row wording (role, group and last visit) and search, Jest-tested, and loading the members with the owner's role change and removal), person.ts (the person sheet's rules: who can be removed and the server's refusals as messages, Jest-tested), walk-ins.ts and use-walk-ins.ts (the walk-ins' rules on the People screen: can one be added or invited, the server's refusals as messages, the row wording, Jest-tested; and loading them, adding one, and saving the email before inviting), invite.ts and use-invite.ts (the invite sheet's rules: can it be sent, the request, the server's refusals as messages, Jest-tested; and sending the invitation), groups.ts and use-groups.ts (the Groups screen's rules and loading: outcomes and messages, Jest-tested, and the owner's actions on the list), owner-home.ts (the owner's Home figures from the week's classes and their plans: today, needs attention, the week, per coach, the attendance rate and no-shows, and the first step an empty studio needs; Jest-tested), attendance-counts.ts (the staff numbers per class: the API's names, and when "came, didn't show, not marked" are shown; Jest-tested) and use-attendance-counts.ts (loads a window's numbers in one request, again on each return to the screen), use-now.ts (a clock that re-renders a screen every so often)
├── src/api/                 the typed API client: client.ts, schema.d.ts (generated), contract-check.ts (calls that must NOT compile)
├── openapi.json             snapshot of the API's schema, the input of the generated types
└── .env.example             EXPO_PUBLIC_API_URL, the API address the app calls
api/                         FastAPI backend (Python, managed with uv)
├── app/
│   ├── main.py              FastAPI app, the /health endpoint, the /scalar docs page, mounts the routers
│   ├── auth.py              POST /auth/login (access + refresh token), POST /auth/refresh, POST /auth/logout
│   ├── class_types.py       GET/POST /class-types, PUT /class-types/{id}, POST /class-types/{id}/archive and /unarchive (a studio's class types, each with the groups it is for; none means everyone; writes are owner-only; archived ones are hidden by default; each has an attendance mode, rsvp or booking, a colour from a palette of 6, and an optional description members read on the class page)
│   ├── groups.py            GET/POST /groups, PUT/DELETE /groups/{id} (a studio's groups, such as Kids and Adults; writes are owner-only; a studio always keeps one group; "everyone" is not a group)
│   ├── sessions.py          POST/GET /sessions, GET/PATCH /sessions/{id}, POST /sessions/{id}/cancel, DELETE /sessions/{id} (a mistaken session, only while nothing is recorded on it and it is not part of a series); the helpers the other session files share (own_session, is_staff, sessions_with_history)
│   ├── bookings.py          PUT /sessions/{id}/rsvp (going / not_going / maybe; seats are limited in booking mode, with a waitlist and its promotion), GET /sessions/{id}/rsvps (staff only: who is coming, in order, with waiting-list positions)
│   ├── cron.py              POST /cron/tick (scheduled work for a timer: needs the X-Cron-Secret header, a wrong one gets 404; tops up every weekly class that has not ended, in every studio, adding only, reminds coaches of classes that ended without a report, asks members "Are you coming?" about classes starting within three hours, then sends the queued push notifications; safe to repeat)
│   ├── series.py            POST /series, PATCH /series/{id} (change the rule and its future sessions), POST /series/{id}/extend, POST /series/{id}/end (stop a series from today: later empty sessions are deleted, booked ones cancelled, the past kept), DELETE /series/{id} (remove a mistaken series completely, only while nothing is recorded on any of its sessions), GET /series, GET /series/{id}/sessions (its classes that have not started, earliest first, cancelled ones included, each with a count of who said going and whether it was changed by hand; read by an owner or the coach who teaches it), GET /series/{id} (a weekly class rule: class type, coach, weekday, start time in studio time, length, capacity, first and last date; an owner creates, an owner reads all and a coach reads the ones they teach; creating one also generates its next four weeks of sessions, POST /series/{id}/extend tops them up)
│   ├── attendance.py        POST /sessions/{id}/attendance (attended or not; check-in opens 15 min before start), and when each participant last came (used by the two people lists)
│   ├── attendance_counts.py GET /attendance-counts?from&to (staff: per class, how many planned going, maybe and waiting, and how many came, did not show or are not marked yet; a coach sees their own classes, an owner all; one request for a whole window)
│   ├── reports.py           PUT /sessions/{id}/report (the coach's class report, with a private note per attendee, saved in one transaction), GET /sessions/{id}/report (staff: the whole report; a member: only the summary, and only if they attended)
│   ├── report_queue.py      GET /report-queue?from&to (staff: the classes that already took place whose report the caller may write, newest first, each with whether a report exists, plus `has_earlier`: whether an older one is waiting; a coach sees their own, an owner all)
│   ├── members.py           GET /members (coaches and owners: everyone in the studio with their role, participant id, group and last visit; emails only for owners), PUT /members/{user_id}/role (owner only: change a role at once; the only owner cannot be demoted, two owners demoting each other take turns on a lock; a coach with upcoming classes or a running series cannot become a member), DELETE /members/{user_id} (owner only: treated as a deleted user in this studio only: notes about them erased, upcoming bookings cancelled, participant anonymized and detached, membership removed; not yourself; a new invite later starts them fresh), DELETE /members/me (anyone: leave this studio, the same clean-up as being removed; the only owner and a coach with upcoming classes are refused)
│   ├── staff.py             GET /staff (owner only: the studio's coaches and owners by name, for the coach picker)
│   ├── invites.py           POST /invites (owner only: invite an email to the studio in a role and group, or a walk-in by `participant_id` with their stored email: accepting gives the account that participant, so its history stays; a one-time link is emailed, only its hash is stored, a new invite replaces the pending one, a failed send keeps nothing), POST /invites/accept (no login: the token creates the account, membership and participant, or an existing account proves its password; returns login tokens; the person must send the current `legal_version`, stored on the membership with the time), POST /invites/preview (no login: the studio, role, email and whether the email already has an account, for the app's set-your-password screen)
│   ├── legal.py             GET /legal (no login: where the user agreement and the privacy policy are hosted and which version is current; from server settings)
│   ├── email_change.py      POST /me/email (current password + new address: mails a one-time link, valid 1 hour, to the NEW address; nothing changes yet), POST /me/email/confirm (no login: the link changes the email, uses itself up and ends every login)
│   ├── password_reset.py    POST /auth/password-reset/request (no login: emails a one-time link, valid 1 hour, only its hash is stored; the answer is the same `202` for any email, so nobody can find out which have an account), POST /auth/password-reset/confirm (no login: the link and a new password under the password rules; replaces the password, uses the link up and ends every login on every device in one transaction; a login that checked the old password during the reset is refused)
│   ├── password_rules.py    what a password must look like (10 to 128 characters with a lowercase letter, an uppercase letter, a digit and a symbol), the same for every way of setting one
│   ├── participants.py      GET /participants/{id}/notes (the notes coaches wrote about a participant: staff see all, a member only the notes shared with them about themselves; POST, PATCH and DELETE /participants/{id}/notes[/{note_id}] write a note outside any class, a coach editing only their own; staff see each note's author by name; GET /participants name search for staff, with each person's group; PUT /participants/{id}/group, an owner moves someone to another group; POST /participants adds a walk-in, someone without an account, with an optional email; GET /participants/walk-ins lists them with their last visit, emails for owners only; PUT /participants/{id}/email, an owner fills in or changes a walk-in's email)
│   ├── visibility.py        which classes a member may see: for everyone, for their group, or ones they already have a plan or attendance for (staff see all)
│   ├── timeline.py          GET /participants/{id}/timeline (a participant's classes, newest first, with booking, attendance, summary and notes; cursor-paginated; staff see all, a member only their own and what was shared)
│   ├── studios.py           POST /studios (no login: opens a studio with its first group and an account for its owner, in one transaction, and returns login tokens; the slug comes from the name, with a random ending when it is taken; an email that has an account is a 409)
│   ├── tenant.py            GET /tenant (the studio named by X-Tenant-Id, with its enabled modules) and PATCH /tenant (an owner changes name, timezone, modules)
│   ├── me.py                GET /me (profile + studio memberships of the logged-in user), PATCH /me (change the name), PUT /me/password (change the password), DELETE /me (delete the account, confirmed with the password)
│   ├── deps.py              shared dependencies: current_user (verifies the Bearer token), TenantCtx (X-Tenant-Id + membership role), require_role (owner > coach > member), require_module (studio has the module on), is_staff (coach or owner), refuse_if_demo (a shared demo login cannot be changed or removed)
│   ├── export_openapi.py    writes the API's OpenAPI schema to a file (python -m app.export_openapi; used by the app's npm run gen:api)
│   ├── text.py              rules shared by every stored free-text field (no NUL characters)
│   ├── deletion.py          what deleting an account erases, anonymizes and keeps (the policy, in one place)
│   ├── config.py            settings read from the environment / .env (DATABASE_URL, JWT_SECRET, CRON_SECRET, the mail settings SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, EMAIL_FROM, which default to Mailpit, INVITE_LINK_BASE and RESET_LINK_BASE, and DEMO_ACCOUNTS)
│   ├── db.py                async engine (checks a pooled connection before reusing it) and the per-request session dependency
│   ├── push.py              push notifications: the outbox rows a waitlist promotion, a cancelled or moved class or a class report that is due writes (`queue_waitlist_promotions`, `queue_class_notices`, `queue_report_reminders`, `queue_rsvp_reminders`, text in the person's language) and `send_pending`, which the tick uses to send them through Expo (a `PushSender` interface behind `get_push_sender`)
│   ├── push_tokens.py       PUT /me/push-tokens (remember this phone's Expo push token for the caller; a token another account held moves to them), DELETE /me/push-tokens (forget the caller's own)
│   ├── models.py            SQLAlchemy models: PushOutbox, PushToken, User, Tenant, Membership, Invite, ClassType, Participant, ClassSeries, ClassSession, Rsvp, ClassReport, ParticipantNote, RefreshToken
│   ├── mailer.py            sending email: a `Mailer` interface behind a FastAPI dependency (`get_mailer`) and an SMTP implementation (encrypted and logged in when SMTP_USER is set); a failed send raises
│   ├── security.py          password hashing (argon2), access tokens (JWT), refresh-token generation and hashing
│   └── seed.py              creates the pilot studio, its people and their participants, plus marked demo studios (a second English one and a Hebrew one with classes) (python -m app.seed)
├── scripts/
│   └── seed_showcase.py     two realistic studios (English and Hebrew, 60 members each, six weeks of classes, RSVPs, reports and notes) for the website screenshots and the hosted demo; wipes the database first and refuses any but one named `aretigo_showcase`
├── migrations/              Alembic
│   ├── env.py               how Alembic connects (URL comes from app settings)
│   └── versions/            one file per schema change
├── tests/
│   ├── conftest.py          test database, migrated_db, client, real-commit and two-studio fixtures
│   └── test_*.py            config, health, mailer, invites, invite_accept, invite_preview, password_reset_request, password_reset_confirm, profile, email_change, members, members_remove, password_rules, migrations, users, tenants, memberships, seed, seed_showcase, security, auth, deps, me, refresh_tokens, logout, refresh, token_families, reuse_detection, tenant_ctx, tenant_isolation, class_types, participants, sessions, rsvps, attendance, modules, tenant_update, capacity, waitlist, booking_race (concurrency and the session row lock), same_studio_links, reports, notes (incl. sharing), report_summaries, report_queue, timeline, series, series_generation, series_edit, series_end, standalone_notes, series_races (edit, extend, end and delete against requests in flight), session_delete, series_delete, account_deletion, studios, nul_characters, seed_demo, session_detail, login_rate_limit, openapi_snapshot, docs
├── alembic.ini
├── .python-version          the Python version, the same on every machine, in CI and in the cloud
├── pyproject.toml           dependencies and tool settings
└── .env.example             template for api/.env
```

</details>

## What comes next

The product is finished as a demo. Before a real studio could use it, it would need:

- its own environment on paid plans that do not sleep, with the timer that sends notifications
- a real email provider, and a limit on password-reset requests
- daily backups, with a restore actually tried
- a check of a new studio owner's email
- the app in the App Store and Google Play

Payments, chat and belt ranks are left out on purpose: each is a project of its own.
