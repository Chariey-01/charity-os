# Sync and data

CharityOS keeps the system of record on the server: Django session auth, PostgreSQL, and uploaded files stored in PostgreSQL.

## What was verified

- Local create, reload, sign-out and sign-in returned the same task and journal entry for one account.
- Production health reports the database is reachable.
- Unauthenticated API calls are refused.
- A second user cannot read or change another user's applications or journal links (automated tests).

## What was not verified

- Laptop-to-phone sync on the owner's real account.
- Clearing a phone browser, reinstalling the APK, and recovering production data.
- Google sign-in completing in a real Google account.

## Rules

- Essential records are not stored only in `localStorage`.
- Journal archive hides an entry; it does not invent history.
- Vision and goal images use the attachments API. They survive a browser restart only if the production database still holds them. That production image round-trip was not re-tested with the owner's files.

## Cross-device

Same email and password on two browsers should show the same server records after refresh. Open PR #15 adds refresh-on-focus and Google account linking; that work is not on `main` and was not merged here.
