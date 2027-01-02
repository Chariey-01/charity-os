# QA report — 2 January 2027

This report records fresh checks. Earlier agent reports were not treated as proof.

## Baseline on `main` (`41853f5`)

| Check | Result |
|---|---|
| `ruff check backend` | passed |
| `ruff format --check backend` | failed: 36 files |
| `manage.py check` | passed |
| `makemigrations --check` | passed |
| backend pytest | 763 passed |
| frontend lint / typecheck | passed |
| frontend tests | 127 passed |
| frontend production build | passed |

## Production probes (no login to the owner's account)

| Check | Result |
|---|---|
| `https://charityos.charity-jk.workers.dev/` | Cloudflare 1042, Worker not found |
| `https://charityos-backend.vercel.app/api/v1/health` | 200, database ok |
| PWA shell, manifest, service worker, icons | 200 |
| Unauthenticated `/api/v1/me` and `/api/v1/tasks` | 403 `not_authenticated` |
| Signup mode | `invite` |
| Google login status | `{"enabled": true, "linked": false}` |
| Google start | returns `https://accounts.google.com/o/oauth2/v2/auth` with state, nonce and PKCE S256 |
| Google consent completed | not done: no owner Google account was used |
| Asset links | 404 on the live origin before this branch is deployed |
| Runtime errors, last 7 days | none reported by Vercel |

## Local journeys after the recovery changes

Disposable account `audit@local.charityos`, timezone Africa/Nairobi, frontend `http://127.0.0.1:5173`.

| Feature | Result |
|---|---|
| Sign in, Today | passed |
| Create task, save notes, complete | passed |
| Journal create, link to task, edit, revisions kept | passed |
| Goal with no measure shows “No measure yet”; 0 of 1 milestones = 0% | passed |
| Roadmaps screen | passed |
| Job application saved; stats 1 recorded, interview 0% of 1 submitted, offer rate withheld until a decision | passed |
| Insights loads; empty week is not given a fake planned percentage | passed |
| Sign out / sign in; task and journal still present | passed |

## After recovery changes

| Check | Result |
|---|---|
| frontend tests | 129 passed |
| frontend lint / typecheck / build | passed |
| focused backend tests for journal links and career summary | passed |
| full backend pytest | 765 passed |

## Not verified

- Physical Android phone
- Android emulator (this machine has no `/dev/kvm`)
- Completing Google consent
- Cross-device sync against production with the owner's account
- Redeploy of this branch (owner merges; no new hosting resource was created)
