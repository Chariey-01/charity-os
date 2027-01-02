# Deployment

## What is live on 2 January 2027

| Piece | Status |
|---|---|
| Public site | `https://charityos-backend.vercel.app` |
| Vercel project | existing `charityos-backend` (Hobby). No new project was created |
| Latest production deployment | `dpl_C7jtQZx4TcTQnN3j4djL3i87UNJA`, READY, source CLI |
| Health | `{"status":"ok","database":"ok"}` |
| Documented Worker | `https://charityos.charity-jk.workers.dev` is down (Cloudflare 1042) |
| Database | connected; connection string was not read |

The live layout is Django serving the PWA and API on one Vercel origin. That matches `CHARITYOS_FRONTEND=django`, not the Worker-in-front guide.

## What this agent did not do

- Did not create a Vercel, Cloudflare, Neon or Render resource
- Did not change production environment variables
- Did not redeploy, because this branch is unmerged and production already serves a working origin
- Did not run destructive tests against production data

## To put this branch live (owner)

1. Review and merge the pull request.
2. Redeploy the existing `charityos-backend` project from the merged commit, including a frontend build so `assetlinks.json` is published.
3. Check `https://charityos-backend.vercel.app/api/v1/health`.
4. Check `https://charityos-backend.vercel.app/.well-known/assetlinks.json`.
5. If the Cloudflare Worker should become the public address again, that is a separate owner decision and needs Cloudflare access.

Function region on the project is currently `iad1`. The repository's `backend/vercel.json` asks for `fra1`. That mismatch was observed, not changed.
