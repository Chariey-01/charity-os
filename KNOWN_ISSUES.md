# Known issues

## Needs owner input

1. **Cloudflare Worker URL is down.** `https://charityos.charity-jk.workers.dev` returns Cloudflare error 1042. The live site is `https://charityos-backend.vercel.app`.
2. **Production is a CLI deployment** of the existing Vercel project `charityos-backend`. It currently exposes Google sign-in, which lives on open PR #15 and is not on `main`.
3. **This recovery branch is not deployed.** Asset links and the journal/career fixes reach production only after merge and a redeploy of that existing project.
4. **GitHub Actions is locked** (`runner_id: 0`, jobs never start). Restore billing if CI should run.
5. **Release signing key** from November 2026 is not on this machine. The delivered APK is debug-signed.
6. **Google Calendar two-way sync** still needs the owner's Calendar OAuth client if it is not already configured. Google sign-in on production started an OAuth URL; consent was not completed here.
7. Open PR #15 and PR #16 are unmerged. This branch does not copy their Google-login or offline-outbox work.

## Still true after this branch

- No physical phone test and no emulator test.
- Offline queue, longer session cookies, and extra rate limits remain on PR #16.
- Simultaneous edits are last-write-wins except where a version is already required.
- Files stay in PostgreSQL, 4 MB each, 100 MB per person.
- Reminders are Web Push, not exact Android alarms.
