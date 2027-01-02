# CharityOS

**A personal operating system: vision → goals → milestones → roadmaps and projects → tasks → schedule → focus → evidence → My Journey → insights.**

| Area | Where in the app | Docs |
|---|---|---|
| My Vision (aspirations, manifestations, who I am becoming; uploaded pictures and supporting links; intention journal; movement from linked goals; revisions kept; realised only with evidence or confirmation) | Plan → My Vision | |
| Goals and milestones (short/medium/long term, priority, review cadence and goal reviews, dependencies, evidence including photos and documents, check-ins, revision history, pause/complete/abandon, year-end carry-forward) | Plan → Goals | |
| Roadmaps (stages, topics, items, criteria, resources; competency assessments with history; learning notes; portfolio projects; paste an outline for any subject; AI Engineering template) | Plan → Roadmaps | [personal-roadmaps.md](docs/personal-roadmaps.md) |
| Projects (separate workspaces: objectives, board/list/timeline, milestones, resources and files, decision log, reviews, focus time, activity) | Plan → Projects | |
| Challenges (30/90/96/365/custom; daily check-ins; pause with reason and resume with the end date extended; milestones; reflections) and group challenges | Plan → Challenges, Me → Community | |
| Weekly planning (focus, capacity, up to five outcomes) and reviews (monthly, quarterly, six-month, annual, goal, project, challenge) with a facts snapshot and kept revisions | Plan → This week / Reviews | |
| Tasks: backlog, checklists, subtasks, waits-for dependencies, repeating tasks (each occurrence kept), time tracked and logged afterwards, evidence; schedule, focus, daily plan (max three primary outcomes) | Today, Tasks, Schedule | [scheduler-design.md](docs/scheduler-design.md) |
| Health and habits (habits and routines with consistency that never counts paused days, sleep, exercise, food, water, reading) kept separate from productivity | Me → Health and habits | |
| My Journey (calendar-year chapters, permanent dated record, journal, year-end review) | Me → My Journey | |
| Insights (this week, direction with blockers, trends, period comparisons with the previous period and last year, lifetime by year, learning competency) | Me → Insights | |
| Phone reminders (Web Push), snooze, reflection and monthly review reminders; private `.ics` feed; two-way Google Calendar sync (needs the owner's Google OAuth client) | Me → Reminders and calendar | [reminders-and-notifications.md](docs/reminders-and-notifications.md), [calendar-integration.md](docs/calendar-integration.md) |
| Optional community: accountability partners, shared snapshots, kudos, comments, activity feed, group challenges, in-app inbox; strictly private by default | Me → Community / Accountability partners | [private-beta.md](docs/private-beta.md) |
| Private beta: invite sign-up, reset links, feedback | Me → Beta admin | [private-beta.md](docs/private-beta.md) |
| Android: installable PWA and a signed TWA APK | | [android-app.md](docs/android-app.md) |
| Deployment ($0: Cloudflare Worker + Vercel + Neon) | | [cloudflare-deployment.md](docs/operations/cloudflare-deployment.md) |

CharityOS began as a private, mobile-first personal scheduler and life tracker. It connects a time-based schedule for any activity (study, errands, exercise, sleep, appointments) with daily plans, authoritative focus time, learning roadmaps, evidence, reflection, and wellbeing. Challenges such as Road to 2027 are dated containers inside it. It intentionally has no composite productivity score.

## Architecture and features

- Django 5.2 + DRF, PostgreSQL, session authentication and CSRF under one origin.
- React 19, strict TypeScript, Vite and Tailwind; responsive installable PWA shell.
- Daily plans retain historical task appearances, atomically carry unfinished work forward, and enforce at most three primary outcomes.
- The server owns the focus timer clock and transition state. A partial unique constraint permits one open session per user; reloads reconstruct display time from server timestamps.
- Arbitrary-depth roadmap nodes (`section`, `topic`, `item`), informational prerequisites, multiple resources and leaf-item progress.
- Note/HTTPS evidence, accomplishments, sleep, exercise, meals, daily water/nutrition, daily reflection and Monday–Sunday weekly review.
- Live-derived focus and planned-appearance metrics. Cancelled time is retained but excluded from ordinary focus analytics.
- **Schedule entries** for any activity with local times in an IANA timezone, categories with colours, a full lifecycle (scheduled, in progress, paused, completed, partially completed, skipped, cancelled, rescheduled), overlap detection with explicit override, and rescheduling that keeps the original record. Focus-tracked entries use the existing server-authoritative `FocusSession`; other entries record actual start/end or minutes. Nothing is completed automatically and unknown actual time is never invented.
- **Mobile-first PWA**: Today, Schedule (day/week/month), Roadmaps, Insights and Profile; quick add; a persistent focus bar; installable with an offline app shell; light and dark themes; foreground reminders.
- **Insights** from real records grouped in the user's timezone: planned vs completed, time by category (each minute counted once), focus, weekly consistency, challenge progress, and a separate health section. Gentle, derived gamification (weekly milestones, balance badges, an optional weekly rhythm streak).

Design and decisions: [docs/scheduler-design.md](docs/scheduler-design.md). Acceptance run and screenshots: [docs/acceptance/](docs/acceptance/README.md).

## Local setup

Prerequisites: Python 3.12+, Node.js 24+, npm, and PostgreSQL 16+ (17 recommended).

```bash
cp .env.example .env
# Set a local secret and database credentials in .env.
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements-dev.txt
(cd backend && ../.venv/bin/python manage.py migrate)
(cd frontend && npm ci)
```

The private developer cluster on the original implementation machine listens on `localhost:5433`; set `POSTGRES_PORT=5433` there. This is local guidance, not a production default. Never alter the system PostgreSQL cluster on 5432 for this project. A configured test role must be able to create test databases.

Each checkout runs its tests in its own database, `test_charityos_<hash of the checkout path>`, which pytest creates at the start of a run and drops at the end. Two checkouts can therefore test at the same time without touching each other. To run a second suite in the same checkout, set `CHARITYOS_TEST_DB=test_<name>`. The override is refused if it lacks the `test_` prefix, or if it uses the reserved `test_charityos*` namespace. That namespace holds the old shared database, other checkouts' automatic names and other sessions' databases. Pass `--reuse-db` yourself only when you know the schema has not changed.

Create the first local account without storing a password in source control:

```bash
(cd backend && ../.venv/bin/python manage.py bootstrap_charityos --email you@example.com --timezone Africa/Nairobi)
```

The command prompts securely, then creates a 96-day primary challenge and default categories (areas), including the scheduler's Social, Learning, Sleep and Custom categories with colours. Existing accounts receive any missing default categories through migration `planning.0006`; it never renames, recolours a chosen colour, unarchives, or re-creates a default you archived. **Profile → Categories → Restore any missing default categories** does the same on demand.

After the account exists, seed the personal development tracks from the roadmap polish pass:

```bash
(cd backend && ../.venv/bin/python manage.py seed_personal_roadmaps --email you@example.com)
```

This creates 13 roadmap containers with nested sections/items and skips any roadmap title that already exists. It never overwrites existing descriptions, progress, tasks, evidence, or nodes. Open the Roadmap tab to read each track's purpose, outcome, working instructions, evidence standard, completion definition, next actions, resources, linked tasks, focus time, and progress.

## Development and validation

```bash
# terminal 1
(cd backend && ../.venv/bin/python manage.py runserver)
# terminal 2 — Vite proxies /api to Django
(cd frontend && npm run dev)

.venv/bin/ruff check backend
.venv/bin/ruff format --check backend
(cd backend && ../.venv/bin/python manage.py check)
(cd backend && ../.venv/bin/python manage.py makemigrations --check --dry-run)
(cd backend && ../.venv/bin/pytest)
(cd frontend && npm run lint && npm run typecheck && npm test && npm run build)
```

## Production

One web service serves everything from one HTTPS origin: Django (gunicorn) answers `/api/` and `/admin/`, and with production settings WhiteNoise serves the built PWA at `/` and the admin's files at `/static/`. `ops/deploy/build.sh` builds it (Python packages, `frontend/dist`, `collectstatic`); `ops/deploy/start.sh` starts it; `python manage.py predeploy` runs before every release and applies migrations automatically only to a database without accounts, otherwise only with an explicit approval code. `render.yaml` describes the recommended hosting (one Render web service and a private PostgreSQL 16 database in Frankfurt). Supply `DJANGO_SETTINGS_MODULE=config.settings.production`, `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, and either `DATABASE_URL` or the five `POSTGRES_*` variables (never both) from the platform secret store. Production enables secure cookies, HTTPS redirect, proxy TLS recognition, HSTS and a Content-Security-Policy. Migration order and rollback notes are in [docs/migrations.md](docs/migrations.md); backups, restores and the restore drill are in [docs/operations/backup-and-restore.md](docs/operations/backup-and-restore.md).

A second, $0 layout puts Cloudflare in front: a Worker (`cloudflare/`) serves the PWA and forwards `/api/`, `/admin/` and `/static/` to Django on another host (Vercel Hobby in the guide), with PostgreSQL on Neon. Django then runs with `CHARITYOS_FRONTEND=external` and answers only requests carrying `CHARITYOS_EDGE_PROXY_SECRET`. Running Django inside Cloudflare's Python Workers was tested and does not fit the Free plan's CPU limit; the measurements, account setup and commands are in the [Cloudflare deployment guide](docs/operations/cloudflare-deployment.md).

Nothing is deployed yet. Deploying, the first account, Android installation, backups, rollback and incidents are in the [production runbook](docs/operations/production-runbook.md). Also read the [deployment plan](docs/operations/deployment-plan.md) (requirements, prerequisites and the go-live gate), the [reverse-proxy guide](docs/operations/reverse-proxy.md) and the [private PWA release checklist](docs/operations/private-pwa-release-checklist.md).

GitHub Actions CI is configured in `.github/workflows/ci.yml` with `permissions: contents: read`. As of 1 Jan 2027 the jobs never start: GitHub reports that the account is locked due to a billing issue, so failed checks are not evidence of test failures. Local results on this maintenance branch are the source of truth until billing is restored.

## Reminders and installation

Install from Chrome's menu (**Install app**) or the signed Android APK ([docs/android-app.md](docs/android-app.md)). Reminders are sent by the server through Web Push, so they arrive while CharityOS is closed; Android may delay them in battery saver and they are not alarms. Details: [docs/reminders-and-notifications.md](docs/reminders-and-notifications.md).

## Current limits (1 Jan 2027)

- Not deployed yet; real-phone, real-Google Calendar and production HTTPS checks are pending (see [the completion report](docs/reports/CHARITYOS-COMPLETION-ACCEPTANCE-MATRIX.md)).
- GitHub Actions cannot run while the account billing lock remains. Local `ruff`, pytest, frontend lint/typecheck/test/build are the verification path.
- User records live in PostgreSQL. The PWA keeps only an offline write outbox in `localStorage` and retries those JSON writes with the original `Idempotency-Key`. File uploads, focus-timer mutations and schedule conflict checks still need a connection. Simultaneous edits of the same field are last-write-wins except where the API already requires `expected_version`.
- Session cookies last 14 days and survive a browser restart. There is no JWT refresh-token pair; CSRF tokens refresh automatically once after a `csrf_failed` response.
- Two-way Google Calendar sync needs the owner's Google OAuth client; until then the read-only `.ics` link is offered. Google sign-in is not on `main`; it is proposed in open PR #15 and is not merged.
- Files are stored in PostgreSQL with a 4 MB per-file and 100 MB per-person limit (the free hosting has no object store).
- No email delivery (reset links are shared by the beta admin), no payments, no AI coach, no wearables, no leaderboards and no composite productivity score, by design.
- Remaining frontend audit findings are in Vitest/Tinypool (dev-only) and need a Vitest 5 upgrade.
