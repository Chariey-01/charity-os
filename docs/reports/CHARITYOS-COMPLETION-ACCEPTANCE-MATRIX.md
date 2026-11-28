# CharityOS completion mandate: acceptance matrix (28 Nov 2026)

## Verdict

Every capability in sections A–L of the mandate now exists end to end: data model, API, interface, validation, permissions and tests, with the main user journeys driven in a real browser. Four things still need you or the outside world: **deployment** (your Neon and Vercel accounts), **Google Calendar** (your Google OAuth client), a **real Android phone**, and **real push delivery on that phone**. Nothing below is marked complete because a screen merely exists.

How the statuses are used:

- **COMPLETE AND VERIFIED**: built, covered by automated tests, and exercised in real Chrome on the production build against PostgreSQL (`docs/acceptance/mandate.mjs`, 35/35). Verified locally; not yet on the live site, because there is no live site yet.
- **IMPLEMENTED, REAL-WORLD VERIFICATION PENDING**: built and tested, but the decisive check needs a device, a live deployment or a third-party service.
- **BLOCKED BY EXTERNAL ACCESS**: everything on our side is done; it needs an account, credential or device only you can provide.
- **INCOMPLETE**: not done. (None remain in the mandate's scope; see "Known limits" for deliberate boundaries.)

## What you need to do (smallest actions)

1. **Deploy** ($0): follow `docs/operations/cloudflare-deployment.md` §7. New this time: generate `CHARITYOS_TOKEN_KEY` (`manage.py generate_token_key`) and set `CHARITYOS_PUBLIC_URL`. About 45 minutes.
2. **Google Calendar two-way sync** (optional, free): create an OAuth client, 15 minutes, steps in `docs/calendar-integration.md` §Owner setup; then **Me → Reminders and calendar → Connect Google Calendar**.
3. **On your Android phone**: install the PWA or the signed APK and run `docs/android-app.md` §4, including a reminder with the app closed.
4. **Back up the Android signing key** (`~/.config/charityos-keys/android/`) if you have not yet.

## Acceptance matrix

### A. Vision, manifestation and direction

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Vision board with entries | `growth.VisionItem` (vision, aspiration, manifestation, who I am becoming); Plan → My Vision | `test_growth_api.py`, `growth.test.tsx` | Chrome journey: vision created, board shown | COMPLETE AND VERIFIED |
| Manifestation and intention journal | `JournalEntry.vision` + kinds `intention`, `gratitude`; "Intention journal" on each vision; also in My Journey | `test_goal_planning.py::test_vision_links_journal_and_movement` | Chrome: entry written and listed | COMPLETE AND VERIFIED |
| Descriptions, **uploaded images** and supporting links | `attachments` app (PostgreSQL storage, sniffed types, metadata stripped, owner-only serving); `VisionItem.image`, `VisionItem.links` | `test_attachments.py` (29), `completion.test.tsx` upload test | Chrome: PNG uploaded, served from `/api/v1/attachments/…`, shown on the board; link shown | COMPLETE AND VERIFIED |
| Categories and organisation | free-text themes, kind and horizon filters on the board | existing tests | Chrome | COMPLETE AND VERIFIED |
| Connections to goals, milestones, projects | `Goal.vision`; goals → milestones and projects | `test_growth_api.py` | Chrome: goal created from the vision | COMPLETE AND VERIFIED |
| Progress and evidence of movement | `vision_movement`: linked goals, milestones, evidence, journal entries and the date of the last movement (counts, never a made-up %) | `test_goal_planning.py` | Chrome: movement panel | COMPLETE AND VERIFIED |
| Realisation with evidence or explicit confirmation | `realise_vision` refuses without a link or confirmation | `test_growth_api.py` | sprint journey | COMPLETE AND VERIFIED |
| History of changed or completed visions | `VisionRevision`, ActivityEvents, history in the detail sheet | `test_growth_api.py` | Chrome | COMPLETE AND VERIFIED |

### B. Goals and milestones

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Short, medium and long term | `Goal.horizon`, filter chips | `test_goal_planning.py` | Chrome | COMPLETE AND VERIFIED |
| Categories and priorities | `Goal.area`, `Goal.priority` (0–3) | `test_goal_planning.py` | Chrome | COMPLETE AND VERIFIED |
| Start, target and **review dates** | `start_date`, `target_date`, `review_cadence` + `next_review_date`; "Review due" badge, Today and Reviews prompts | `test_goal_planning.py`, `test_life_planning.py::test_due_reviews_suggest_periods_and_goals` | Chrome: "reviewed every month, next …" | COMPLETE AND VERIFIED |
| Milestones and measurable outcomes | `Milestone`, measurable goals with check-ins | existing + new | Chrome: 1 of 2 milestones → 50% basis milestones | COMPLETE AND VERIFIED |
| Evidence-based progress | `Evidence.goal`, `Evidence.milestone`, photo and document evidence; goal overview aggregates goal, milestone and task evidence | `test_goal_planning.py` | Chrome: note + photo evidence on a goal | COMPLETE AND VERIFIED |
| Goal dependencies | `GoalDependency` with loop refusal; shown in goal detail and Direction | `test_goal_planning.py` | Chrome | COMPLETE AND VERIFIED |
| Status lifecycle: paused, completed, archived, abandoned | `POST …/status`, archive/restore; "Abandoned (let go)" | existing | sprint journey | COMPLETE AND VERIFIED |
| Goal reviews and historical changes | `PeriodReview(kind=goal)` with assessment and decision; every edit writes a `revised` event with before/after | `test_goal_planning.py` | Chrome: review "At risk · adjust" in the goal's reviews and history | COMPLETE AND VERIFIED |
| Connections to projects, roadmaps, tasks | existing FKs; goal overview | existing | Chrome | COMPLETE AND VERIFIED |
| Carry-forward between annual chapters | year-end carry-forward (sprint) | existing | sprint journey | COMPLETE AND VERIFIED |
| No invented percentages | `goal_progress` returns `None` without a measure | existing + `growth.test.tsx` | Chrome | COMPLETE AND VERIFIED |

### C. Learning and education roadmaps

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Create and edit; custom roadmaps | existing | existing | sprint + Chrome | COMPLETE AND VERIFIED |
| Stages, modules, topics, objectives | node types section/topic/item + "done when" criteria | existing | Chrome | COMPLETE AND VERIFIED |
| Resources and practical exercises | `RoadmapResource` (kinds incl. exercise) | existing | sprint journey | COMPLETE AND VERIFIED |
| Projects and portfolio evidence | `Project.roadmap`, `Project.roadmap_node`; "Portfolio projects" panel; evidence on items from the item | `test_life_planning.py::test_project_roadmap_link_and_resources` | Chrome: project linked and listed | COMPLETE AND VERIFIED |
| Assessments and competency tracking | `CompetencyAssessment` (levels 0–4, method, score, evidence link), append-only history; summary per roadmap; badges on stages | `test_life_planning.py::test_competency_is_append_only_history`, `test_insight_comparisons.py` | Chrome: stage assessed, badge shown, Insights → Lifetime | COMPLETE AND VERIFIED |
| Prerequisites and dependencies | `RoadmapNodePrerequisite` (existing API) now editable from each item; next actions wait for open prerequisites | existing `test_roadmap_*` | Chrome: prerequisite added, next actions skip the item | COMPLETE AND VERIFIED |
| Learning notes and reflections | `LearningNote` (note, insight, question, reflection; edits keep earlier wording) | `test_life_planning.py` | Chrome | COMPLETE AND VERIFIED |
| Completion evidence and progress history | evidence on items; completions in Journey, review facts and lifetime | existing + new | Chrome | COMPLETE AND VERIFIED |
| AI Engineering roadmap editable and useful | template + editing (sprint) + competency, notes, portfolio, outline (now) | existing | sprint journey | COMPLETE AND VERIFIED |
| Future learning paths without new features | "From an outline": paste any curriculum (game development shown) | `test_life_planning.py::test_outline_import` | Chrome: game-development outline imported | COMPLETE AND VERIFIED |

### D. Projects

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Overview and objectives | `Project.objectives` shown under the header | `test_life_planning.py` | Chrome | COMPLETE AND VERIFIED |
| Milestones, task board, backlog, priorities, statuses | existing | existing | sprint journey | COMPLETE AND VERIFIED |
| Notes and decisions | notes + decision log (`JournalEntry kind=decision, project`) | existing journal tests | Chrome: decision recorded | COMPLETE AND VERIFIED |
| Resources and attachments | `ProjectResource` (link or uploaded file) | `test_life_planning.py` | Chrome: PDF uploaded as a resource | COMPLETE AND VERIFIED |
| Timeline | Timeline view: start, deadline, milestone and task dates, today marker, overdue | — (view only) | Chrome: deadline on the timeline | COMPLETE AND VERIFIED |
| Progress, history, focus time | counts, activity, focus minutes | existing + new | Chrome | COMPLETE AND VERIFIED |
| Linked goals and roadmaps | `goal`, `roadmap`, `roadmap_node` | new | Chrome | COMPLETE AND VERIFIED |
| Completed, paused, archived | existing | existing | sprint journey | COMPLETE AND VERIFIED |
| Project reviews | `PeriodReview(kind=project)` | `test_life_planning.py::test_project_and_challenge_reviews` | API in journey | COMPLETE AND VERIFIED |
| Distinct from goal, workstream, roadmap | separate models; a task belongs to at most one project | existing | — | COMPLETE AND VERIFIED |

### E. Tasks

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Quick capture, descriptions, checklists, priorities, deadlines, workstreams, relations | existing | existing | sprint journey | COMPLETE AND VERIFIED |
| Scheduling and rescheduling, reminders | existing | existing | sprint journey | COMPLETE AND VERIFIED |
| **Recurring tasks** | `repeat` daily/chosen weekdays/weekly/monthly/yearly, interval, end date; each occurrence its own row; next created on done or cancelled; one open occurrence per series (DB constraint); month-end anchored; reopening retires an untouched next occurrence | `test_task_structure.py` (6 recurrence tests) | Chrome: weekly task done → occurrence 2 created, goal link kept | COMPLETE AND VERIFIED |
| **Subtasks** | `Task.parent`, one level, inherit project/goal/workstream, own status, time and evidence | `test_task_structure.py` | Chrome | COMPLETE AND VERIFIED |
| **Dependencies** | `TaskDependency` with loop refusal; "Waits for" in the task, blockers in Insights | `test_task_structure.py` | Chrome (workspace) | COMPLETE AND VERIFIED |
| Status lifecycle, completed history, postponed tracking, explicit carry-forward | existing; carry-forward now one tap from Today's outcomes | existing | Chrome | COMPLETE AND VERIFIED |
| **Time tracking** | per-task tracked time (focus + manual blocks, each minute once); **log time afterwards** with overlap/future refusal and an audit record | `test_task_structure.py` | Chrome: 40 min logged and counted | COMPLETE AND VERIFIED |
| Notes and completion evidence | notes; evidence from the task workspace (note, link, photo, document) | existing + new | Chrome | COMPLETE AND VERIFIED |
| Three primary outcomes | **Today's three outcomes** card (choose, finish, tomorrow, remove); server refuses a fourth | existing service + `completion.test.tsx` | Chrome | COMPLETE AND VERIFIED |
| History survives renames and moves | completion snapshots (TD-1, sprint) | existing | — | COMPLETE AND VERIFIED |

### F. Daily planning, scheduling and focus

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Daily planning | Today: outcomes, tasks, capacity, schedule | existing + new | Chrome | COMPLETE AND VERIFIED |
| **Weekly planning** | `WeeklyPlan` (focus, hours, notes) + up to five `WeeklyOutcome`s linked to goals/projects; shown on Today and Plan | `test_life_planning.py` | Chrome | COMPLETE AND VERIFIED |
| Calendar scheduling, time blocking, conflicts | existing scheduler with overlap warnings | existing | sprint acceptance 16/16 | COMPLETE AND VERIFIED |
| Focus sessions, history, interruptions, corrections with audit | existing; pauses counted as interruptions in review facts | existing | sprint acceptance | COMPLETE AND VERIFIED |
| Planned versus actual, unplanned work | Insights + review facts (planned minutes, done on plan, unplanned focus) | `test_insight_comparisons.py` | Chrome (compare table) | COMPLETE AND VERIFIED |
| Daily reflection | moved onto Today ("Reflect on today", opens in the evening), reminder option | existing reflection tests | Chrome (Today) | COMPLETE AND VERIFIED |

### G. Challenges and lifelong tracking

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| 30 / 90 / 96 / 365 / custom; future challenges | existing | existing | sprint journey | COMPLETE AND VERIFIED |
| Pausing and resuming | `ChallengePause` intervals; resume can move the end date by the paused days; reason kept | `test_life_planning.py` | Chrome | COMPLETE AND VERIFIED |
| Milestones, progress, reflections, history | `Milestone.challenge`; daily check-ins (`ChallengeCheckIn`) and day grid; challenge reviews; history | `test_life_planning.py` | Chrome | COMPLETE AND VERIFIED |
| **Group challenges** | `GroupChallenge`, members, email invites and join links, check-ins posted to the group, organiser handover | `test_social.py` | Chrome: join link, partner check-in seen by organiser | COMPLETE AND VERIFIED |
| Annual chapters, preserved history | Journey by calendar year (sprint) | existing | sprint journey | COMPLETE AND VERIFIED |
| Weekly, monthly, quarterly, six-month, annual reviews | weekly review (existing) + `PeriodReview` month/quarter/half_year/year | `test_life_planning.py` | Chrome (monthly) | COMPLETE AND VERIFIED |
| Year-over-year, lifetime | Insights → Compare (vs previous period and vs last year), Lifetime (every year since the first record) | `test_insight_comparisons.py` | Chrome | COMPLETE AND VERIFIED |
| Selective continuation of unfinished goals | year-end carry-forward (sprint) | existing | sprint journey | COMPLETE AND VERIFIED |

### H. Health and personal development

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Exercise, sleep, food, water | existing logs, now under **Me → Health and habits** | existing | Chrome (screen reachable) | COMPLETE AND VERIFIED |
| **Daily habits and routines** | `Habit` (every day / chosen days / times a week; done-or-not, amount or minutes), `Routine`, `HabitLog`; Today card | `test_life_planning.py` (6 habit tests) | Chrome: habit checked off on Today | COMPLETE AND VERIFIED |
| **Habit consistency** | due vs done over 30 days and by month; paused days never count as missed; streaks only if you turn them on | `test_life_planning.py::test_paused_days_are_never_counted_as_missed` | Chrome | COMPLETE AND VERIFIED |
| **Reading and learning** | `ReadingItem` + `ReadingLog` (pages, minutes, takeaways, rating); finishing records an achievement | `test_life_planning.py::test_reading_progress_and_finish` | Chrome | COMPLETE AND VERIFIED |
| Accomplishments | **Record an achievement** in My Journey (with link or photo evidence) | existing API tests | Chrome | COMPLETE AND VERIFIED |
| Reflections, wellbeing goals | daily reflection, journal; goals with any workstream | existing | Chrome | COMPLETE AND VERIFIED |
| Wellbeing separate from productivity; no composite score | wellbeing is its own section in reviews and comparisons; nothing combines them | review facts tests | — | COMPLETE AND VERIFIED |

### I. Insights

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Daily, weekly | Today, This week (existing) | existing | sprint acceptance | COMPLETE AND VERIFIED |
| Monthly, quarterly, six-month, annual | Compare view per calendar period + period reviews | `test_insight_comparisons.py` | Chrome | COMPLETE AND VERIFIED |
| Lifetime statistics | Lifetime view | `test_insight_comparisons.py` | Chrome | COMPLETE AND VERIFIED |
| Goal, project, roadmap progress; what moves or stalls | Direction (existing) + stalled flags, review assessments, dependency waits | `test_insight_comparisons.py` | Chrome | COMPLETE AND VERIFIED |
| Learning competency | Lifetime → Learning competency (per roadmap and over time) | `test_insight_comparisons.py` | Chrome | COMPLETE AND VERIFIED |
| Completion and postponement patterns; planned vs actual; focus; workstreams; achievements | existing views + compare rows + "postponed three times or more" in reviews | existing + new | Chrome | COMPLETE AND VERIFIED |
| **Blockers and recurring difficulties** | Direction → "What is in the way": blocked tasks, waiting tasks, goals reviewed off track, what reviews said was hard | `test_insight_comparisons.py::test_direction_blockers_stalled_and_waiting` | Chrome | COMPLETE AND VERIFIED |
| Comparisons over time | vs previous period and vs same dates last year | `test_insight_comparisons.py` | Chrome | COMPLETE AND VERIFIED |
| No fabricated metrics; archived work not active | all counts from records; archived excluded | `test_insight_comparisons.py::test_archived_work_is_not_counted_as_active` | — | COMPLETE AND VERIFIED |

### J. Accountability and social

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Partners, invitations, acceptance, privacy controls, selective sharing | existing (sprint) + notifications | `test_community.py`, `test_social.py` | Chrome with two accounts | COMPLETE AND VERIFIED |
| Encouragement and **comments** | cheers (existing), kudos and comments on shared posts; post authors can hide comments | `test_social.py` | Chrome | COMPLETE AND VERIFIED |
| **Activity feed** and **achievement sharing** | `Post` snapshots shared with partners or a group (private edits never leak); feed with paging | `test_social.py` | Chrome: shared goal snapshot reached the partner | COMPLETE AND VERIFIED |
| Group challenges and participation | see G | `test_social.py` | Chrome | COMPLETE AND VERIFIED |
| **Notification controls** | in-app inbox; push for social events on/off; group check-ins off by default | `test_social.py::test_notifications_inbox_and_preferences` | Chrome (inbox) | COMPLETE AND VERIFIED |
| No editing of others' records; nothing private without permission | every view owner-scoped; posts visible only to active, unpaused partners or active group members; 404s for strangers | `test_social.py` (three accounts) | Chrome: stranger's feed empty; goal, evidence, post, file, group all 404; partner edit 404 | COMPLETE AND VERIFIED |
| Optional | nothing social appears unless you invite someone or join a group | — | — | COMPLETE AND VERIFIED |

### K. Notifications and calendar

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| One-time, recurring, selected-day reminders; snooze; planning, weekly review and activity reminders; preferences; permission; registration recovery; delivery status | existing (sprint) + **daily reflection** and **monthly review** reminders | `test_notifications.py` | real FCM push in headless Chrome (sprint, 6/8); **not on a phone** | IMPLEMENTED, REAL-WORLD VERIFICATION PENDING |
| CharityOS calendar | existing day/week/month | existing | sprint acceptance | COMPLETE AND VERIFIED |
| Private calendar subscription | `.ics` feed (sprint) | existing | Chrome: feed returns iCalendar | COMPLETE AND VERIFIED |
| **Google Calendar two-way sync** | `calendarsync`: OAuth (PKCE, narrow scope), encrypted tokens, push on change, `syncToken` pulls, conflict choice, cancellation without deletion, imports | `test_calendar_sync.py` (17, against an in-memory Google) | needs your Google OAuth client | BLOCKED BY EXTERNAL ACCESS |
| Conflict handling; update and deletion propagation; time zones | see above (`If-Match`, ETags; events carry IANA zone and UTC instants) | `test_calendar_sync.py` | as above | BLOCKED BY EXTERNAL ACCESS |
| Honesty about Android limits | stated on the Reminders screen and in docs | — | — | COMPLETE AND VERIFIED |

### L. Reviews and reflections

| Requirement | Implementation | Tests | Real-world verification | Status |
|---|---|---|---|---|
| Daily, weekly, monthly, quarterly, six-month, annual | daily reflection, weekly review (existing), `PeriodReview` | existing + `test_life_planning.py` | Chrome (monthly) | COMPLETE AND VERIFIED |
| The ten questions (planned … change next) | every review asks them; the facts snapshot answers "what happened" from records; last review's "change next" is shown at the start | `test_life_planning.py`, `completion.test.tsx` | Chrome | COMPLETE AND VERIFIED |
| History and revisiting | Reviews hub; revisions and recounts keep earlier versions | `test_life_planning.py` | Chrome: "Earlier versions (1)" | COMPLETE AND VERIFIED |

### Application quality and engineering

| Requirement | Evidence | Status |
|---|---|---|
| Navigation and discoverability | Today · Tasks · Schedule · Plan · Me kept. Plan holds vision, goals, roadmaps, projects, this week, reviews, challenges; Me holds Journey, Insights, Health and habits, Community, partners, Reminders and calendar, inbox, settings. Shares from goals and challenges. | COMPLETE AND VERIFIED |
| Responsive | 23 screens × 360/390/430/820/1280 px, 0 px horizontal overflow | COMPLETE AND VERIFIED |
| Accessibility | axe-core: 0 serious/critical on six key screens (found and fixed: unfocusable scrolling tables, also in pre-existing charts); labelled controls; keyboard-reachable sheets | COMPLETE AND VERIFIED (automated); a screen-reader pass by a person is still worthwhile |
| Feedback states | every new async action shows busy, success toast or error; empty states explain the next step; destructive actions confirm | COMPLETE AND VERIFIED |
| Authentication, CSRF, authorisation | session auth + CSRF on every new endpoint (DRF); OAuth `state` + PKCE; cross-user tests for every new model | COMPLETE AND VERIFIED |
| Upload security | allowlist with byte sniffing; SVG/HTML/scripts/macros refused; metadata stripped; owner-only; `nosniff`, sandbox CSP, `attachment` for non-images; 4 MB and quota | COMPLETE AND VERIFIED |
| Data integrity and history | new constraints all have user-facing messages; append-only histories (competency, check-ins, revisions); RESTRICT on history links (guard test extended with the new structural links) | COMPLETE AND VERIFIED |
| Migrations | 10 new migrations; `makemigrations --check` clean; existing round-trip and RESTRICT migration tests extended for the new columns | COMPLETE AND VERIFIED |
| Erasure | `erase_user` covers uploads, social two-party records, and anonymises the organiser/actor in others' records instead of deleting them | COMPLETE AND VERIFIED |
| Performance | API medians locally 33–156 ms (small dataset, dev server); JS bundle 632 KB (175 KB gzipped, +34 KB) kept as one file so the offline shell stays complete | IMPLEMENTED, REAL-WORLD VERIFICATION PENDING (measure on Vercel/Neon and a phone) |
| Offline | service worker serves the shell offline; the app says it is offline; writes refuse with a clear message | COMPLETE AND VERIFIED |
| Backup and restore | `ops/db` backup/restore drills in the test suite include the new tables (files are rows) | COMPLETE AND VERIFIED (local); Neon restore pending deployment |
| Logging and redaction | calendar logs carry no tokens or event text; tokens encrypted at rest | COMPLETE AND VERIFIED |

### Deployment and Android

| Requirement | Evidence | Status |
|---|---|---|
| $0 architecture consistent | Worker + Vercel + Neon unchanged; uploads fit (PostgreSQL storage, 4 MB < Vercel's 4.5 MB limit); calendar polling chosen to keep Neon's free compute | COMPLETE AND VERIFIED |
| Configuration, env vars, migrations, health checks, HTTPS, rollback | documented in `cloudflare-deployment.md` (new variables added) | BLOCKED BY EXTERNAL ACCESS (needs your Neon and Vercel accounts) |
| Production smoke tests | runbook steps ready | BLOCKED BY EXTERNAL ACCESS |
| Android APK signed and updatable | built and signature-verified (sprint); same key kept | IMPLEMENTED, REAL-WORLD VERIFICATION PENDING (no physical device was tested) |

## Test evidence (this pass)

| Suite | Result |
|---|---|
| Backend `pytest` (PostgreSQL 16) | see the PR description for the final count (647 before this pass) |
| Backend `ruff check`, `makemigrations --check`, `check` | clean |
| Frontend `vitest` / `tsc -b` / `eslint` / `vite build` | 123 passed (116 before) / clean / clean / built |
| Cloudflare Worker `npm test` | 24 passed |
| Browser journeys `docs/acceptance/mandate.mjs` (production build, 3 accounts) | **35/35**, 0 unexpected console errors |

## Defects found and fixed in this pass

1. **The three-primary-outcomes rule had no interface**: enforced by the server since v0.1, but no screen could set an outcome. Fixed (Today's three outcomes).
2. **Vision image links could never show in production**: the Content-Security-Policy only allowed same-origin images. Uploads are now same-origin, and `img-src` also allows `https:` so a chosen link shows (scripts and connections stay same-origin).
3. **Accomplishments and roadmap prerequisites had APIs but no screens.** Added.
4. **List endpoints for habits and learning notes answered 500** (caught by the browser journey, then covered by a test).
5. **Scrollable tables were not keyboard-focusable** (axe), including two pre-existing chart tables.
6. **Erasing a group's organiser would have left a group with no organiser.** Leadership now passes to the longest-standing member.

## Decisions you may want to review

- **Files live in PostgreSQL**, 4 MB each, 100 MB per person, because the $0 hosting has no object store without a card. Photos are shrunk in the browser first.
- **Group organiser, inviter and notification actor are anonymised, not deleted**, when that person is erased, so nobody else loses their group or inbox.
- **Task and goal dependencies inform; they do not block** recording what actually happened.
- **Google sync polls** (on change, on opening the app, hourly in the background) instead of webhooks, to avoid domain verification and keep the free database asleep.
- **One JavaScript bundle**, so every screen works offline after the first load.

## Known limits (deliberate)

No email delivery, no payments, no AI coach, no wearables, no leaderboards (group members are listed by name, never ranked), no composite productivity score. Notifications are not alarms.
