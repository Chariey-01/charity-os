# Calendar integration design

CharityOS remains the source of truth for **what** the user intends to do and **why** it matters. A calendar is the source of truth for **when** a block is scheduled. A CharityOS `FocusSession` records **what actually happened**.

> **Update (scheduler phase):** `scheduling.ScheduleEntry` now exists and is the provider-neutral planned block described below as `CalendarBlock`. A future `CalendarLink` should reference a schedule entry rather than introduce a second block model. See [scheduler-design.md](scheduler-design.md).

## Proposed boundary

- `Task` and `RoadmapNode`: durable work identity and context.
- `DailyPlanItem`: the task's appearance on a particular local day.
- Future `CalendarLink`: provider, provider account, external event id, CharityOS task, optional daily-plan item, last provider revision, sync state, and timestamps.
- Future `CalendarBlock`: planned start/end, IANA timezone, source, cancellation state, and optional link to a focus session.
- `FocusSession`: server-authoritative actual start, pause intervals, end, and duration. Calendar changes never rewrite focus history.

## Google Calendar first

OAuth credentials should be encrypted at rest and isolated from the session-auth system. The integration should request the narrowest practical calendar scopes. OAuth callbacks create a provider account record; they do not create a second CharityOS identity.

Outbound sync creates or updates an event with a stable CharityOS identifier in private extended properties. Inbound sync imports only opted-in calendars/events. A unique `(provider_account, external_event_id)` constraint and the private CharityOS identifier prevent duplicates.

## Update and cancellation rules

- CharityOS title or planned-time edits update a linked event unless the link is disconnected.
- Calendar time edits update the planned block, never the Task's meaning or actual FocusSession.
- Calendar cancellation marks the block cancelled; it does not delete the Task, evidence, or history.
- CharityOS task completion may annotate the event but should not delete it.
- Provider revisions/ETags and webhook message ids make updates idempotent.
- Conflicts retain both revisions for audit and ask the user which planned time to keep.

## Timezones

Store timestamps in UTC and retain the event's IANA timezone. Render and group using the user's selected timezone. All-day events remain local dates and must not be converted into midnight UTC blocks. DST transitions use timezone-aware datetimes; planned duration is derived from instants, not wall-clock text.

## Planned versus actual

Calendar duration is planned time. Focus duration is actual, calculated from backend timestamps minus pauses. Analytics may compare these values, but must not treat calendar attendance as evidence of completed work.

## Low-risk `.ics` export

An export endpoint can later generate a single `VEVENT` for a chosen task and planned block with a stable UID, escaped text, UTC timestamps, and CharityOS task URL. This requires no OAuth and does not establish two-way sync. It should be added only after users can explicitly choose a planned start, duration, and timezone.

## Delivery sequence

1. Add provider-neutral calendar link/block models and audit events.
2. Add `.ics` export.
3. Add Google OAuth and outbound create/update/cancel.
4. Add webhooks plus periodic reconciliation.
5. Add opt-in inbound import and conflict UI.

Historical CharityOS records remain independent of provider availability, token expiry, challenge boundaries, and calendar deletion.

## Implemented (28 Nov 2026): two-way Google Calendar sync

Code: `backend/calendarsync/` (models, `sync.py`, `google.py`, `views.py`), the Reminders and calendar screen (`frontend/src/features/reminders/GoogleCalendarPanel.tsx`), tests in `backend/tests/test_calendar_sync.py` against an in-memory Google (`tests/fake_google.py`).

| Rule above | How it is implemented |
|---|---|
| Narrowest scope | `calendar.app.created` (+ `openid email` to show which account is connected). CharityOS creates one secondary calendar called "CharityOS" and can only see and change that calendar. |
| Credentials encrypted, separate from sign-in | `GoogleCalendarAccount` stores refresh/access tokens encrypted with Fernet (`CHARITYOS_TOKEN_KEY`). OAuth uses PKCE and a per-session `state`; it never creates a CharityOS identity. |
| Outbound create/update/cancel | Every save of a planned block queues it (`post_save` signal) and pushes right after commit; the scheduler retries anything still queued. Events carry the entry id in private extended properties, so retries never duplicate. Finished blocks are marked ✓, skipped ones "Skipped:", cancelled or rescheduled ones are deleted from Google. |
| Calendar edits move the planned block only | Pull uses `syncToken` incremental sync. A moved event moves a block that is still `scheduled`; once a block has started, CharityOS's record wins and the event is put back. Tasks, focus sessions and evidence are never touched. |
| Cancellation never deletes | An event deleted in Google cancels a scheduled block (with a note) and nothing else. |
| Conflicts keep both revisions | `If-Match` with the stored ETag detects concurrent edits; both versions are stored on the link and the user chooses (Keep CharityOS / Keep Google); a notification is sent. |
| Inbound import | Timed events created in the CharityOS calendar in Google become planned blocks (switchable). All-day events are left alone. |
| Reconciliation | Expired `syncToken` (410) triggers a full resync. Token refresh on 401; a revoked or expired grant marks the connection "Reconnect" instead of failing silently. |

When sync runs: on every change (immediately), whenever the app is opened (`GET /calendar/google?refresh=1`, at most every 2 minutes), and from the Cloudflare cron through `/internal/reminders/dispatch`, which now also syncs accounts with queued changes or not synced for `CHARITYOS_CALENDAR_PULL_MINUTES` (default 60, chosen so a free Neon database is not kept awake). Google push webhooks are not used: polling with `syncToken` needs no domain verification and is enough for one person's calendar.

The read-only `.ics` link stays available and needs no Google permission.

### Owner setup (about 15 minutes, free)

1. Open [Google Cloud Console](https://console.cloud.google.com/) with your Google account and create a project called "CharityOS". No billing account is needed for the Calendar API.
2. **APIs & Services → Library**: enable **Google Calendar API**.
3. **APIs & Services → OAuth consent screen**: user type **External**; app name "CharityOS"; your email as support and developer contact. Add the scopes `.../auth/calendar.app.created`, `openid` and `email`. Under **Test users**, add your own Gmail address (and any beta tester who wants sync).
4. **Credentials → Create credentials → OAuth client ID → Web application**. Authorised redirect URI: `https://charityos.charity-jk.workers.dev/api/v1/calendar/google/callback`.
5. In Vercel, set `CHARITYOS_GOOGLE_CLIENT_ID`, `CHARITYOS_GOOGLE_CLIENT_SECRET`, `CHARITYOS_GOOGLE_REDIRECT_URI` (the URI above) and `CHARITYOS_TOKEN_KEY` (from `manage.py generate_token_key`), then redeploy.
6. In CharityOS: **Me → Reminders and calendar → Connect Google Calendar**.

Honest limits:
- While the Google app is in **Testing** status, Google ends refresh tokens after about 7 days. CharityOS then shows "Reconnect" (nothing is lost; queued changes wait). To stop that, publish the app in the consent screen; Google may ask for verification of the requested scope before it is shown to people outside your test users.
- Not yet verified against Google's real servers: the flow is tested end to end against an in-memory Google that follows the Calendar v3 contract. The first real connection is the remaining check.
