# Engineering journal

Dated notes from the 2 January 2027 audit and recovery. Times are UTC.

## 2027-01-02 12:03 — Inspection

- Component: repository, GitHub, production
- Problem: establish what is actually running before changing code
- Investigation: `git status` on `main` was clean at `41853f5`. PR #14 is merged. Open PRs: #15 (`feature/account-sync`, Google sign-in) and #16 (`recovery/2027-maintenance`). Documented Worker URL `https://charityos.charity-jk.workers.dev` returned Cloudflare error 1042. Live app is `https://charityos-backend.vercel.app`: health `{"status":"ok","database":"ok"}`, PWA shell, invite-only signup, Google login start enabled.
- Root cause: production was deployed from CLI onto the existing Vercel project `charityos-backend`, not from the documented Cloudflare Worker. Production currently includes Google sign-in endpoints that are not on `main`.
- Changes: none yet
- Tests: production probes only
- Remaining: Worker URL is down; GitHub Actions jobs fail in ~2s with `runner_id: 0`

## 2027-01-02 12:06 — Baseline on main

- Component: local verification
- Problem: record failures before edits
- Investigation: ruff check passed; `ruff format --check` wanted 36 files; Django check and makemigrations passed; pytest **763 passed**; frontend lint/typecheck passed; **127** frontend tests passed; production build passed
- Root cause: formatting drift on `main`
- Changes: none during baseline
- Evidence: `/tmp/charityos-baseline/` on the audit machine

## 2027-01-02 12:17 — Recovery branch

- Component: journal, tasks, career statistics, Android
- Problem: journal entries could not be edited from My Journey, could not be linked to a task, and a new entry did not refresh the timeline. Task notes existed on the API but the form labelled description as notes. Career centre had no statistics. Production `/.well-known/assetlinks.json` returned 404. Documented Android host is down.
- Investigation: reproduced locally with a disposable Nairobi account
- Root cause: missing UI and a missing journal-to-task foreign key; TWA metadata never added to the Django-hosted PWA
- Changes: see the pull request on `cursor/charityos-audit-recovery-b638`
- Tests: focused backend tests, 129 frontend tests, full backend suite 765 passed, browser journeys on `http://127.0.0.1:5173`
- Remaining: production still serves the previous CLI deployment until the owner merges and redeploys; no physical phone; no emulator (`/dev/kvm` absent)

## 2027-01-02 12:27 — Debug APK

- Component: Android
- Problem: mandatory downloadable APK
- Investigation: built a Trusted Web Activity pointing at the live HTTPS origin
- Changes: `android/` project, debug APK
- Tests: `aapt`/`apksigner` inspection. Emulator and physical device were not available
- Evidence: `/opt/cursor/artifacts/charityos-1.0.1-debug.apk`
