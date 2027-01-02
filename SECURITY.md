# Security

## Confirmed on production (2 January 2027)

- HTTPS, HSTS, CSP, `X-Frame-Options: DENY`, `nosniff`
- Session CSRF cookie is `Secure` and `SameSite=Lax`
- Unauthenticated private API calls return 403
- Signup is invite-only
- Health endpoint does not leak database details
- Unknown API paths return a generic 404, not a debug page

## Confirmed in code and tests

- Passwords use Django's hasher
- Queries are scoped to the signed-in owner
- Related journal goals, projects and tasks must belong to the same user
- Uploads are type-checked and stored in PostgreSQL
- Production settings refuse a weak secret key

## Outstanding

- GitHub Actions cannot currently run
- Production Google client secrets exist as Vercel secrets; values were not read or printed
- Debug APK signing is not a release key
- Rate limits added on open PR #16 are not on `main`
- Direct access to the Vercel backend is expected in the current layout, because the Cloudflare Worker is not in front of it

No credentials were written into this repository.
