# Architecture

CharityOS is a same-origin app: React PWA + Django REST API + PostgreSQL.

- Browser talks to one HTTPS origin.
- Django session cookies and CSRF protect writes.
- Hash routes (`/#/today`) keep refreshes on `/`.
- Progress numbers are derived from records. Empty denominators return no percentage.
- Files are stored in PostgreSQL.

More detail: [docs/architecture.md](docs/architecture.md), [docs/domain-model.md](docs/domain-model.md), [docs/scheduler-design.md](docs/scheduler-design.md).

Live production on 2 January 2027 serves this monolith from the existing Vercel project. The Cloudflare Worker described in the operations guide is not currently answering.
