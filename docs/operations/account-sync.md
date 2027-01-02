# Account continuity and recovery

CharityOS uses the same Django user UUID on every device. PostgreSQL holds profile data, tasks, goals, projects, career records, learning progress, achievements and uploaded bytes. AttachmentBlob stores the files alongside the ownership and checksum metadata in Attachment. Back up the complete database. An image URL or an APK alone cannot restore these records.

## Google identity

1. Keep password login and the existing invitation process enabled. An invited owner signs in once with the existing CharityOS account, then opens **Me → Account and privacy → Link Google account**. Choose the verified Google account with the same email.
2. On another device, choose **Sign in with Google**. A successful exchange creates a separate Django session on the same user. It does not create a user, grant an invite or match a stranger by email. The verified Google subject is unique. Losing Google access still leaves password login and the existing reset procedure available.
3. Linkage is separate from Google Calendar. Sign-in uses only OpenID and email. No Google access or refresh token is persisted for login.

For deployment, register a Google web application with the exact public HTTPS callback ending in `/api/v1/auth/google/callback`. Use the Cloudflare origin, which must also appear in DJANGO_CSRF_TRUSTED_ORIGINS. Configure GOOGLE_LOGIN_CLIENT_ID, GOOGLE_LOGIN_CLIENT_SECRET and GOOGLE_LOGIN_REDIRECT_URI on the backend. Store the secret in the provider secret store. Redact OAuth query strings from access logs. Leave all three unset to keep password-only access. The sign-in button is hidden when unconfigured. Apply users.0004_googleidentity after a verified backup and before enabling login.

Google issues a one-use code. The server checks the session, state, expiry, PKCE, Google signature, issuer, audience, authorised party when present, nonce and verified email. A link also requires the original authenticated session and matching email. The callback does not accept a destination from the browser.

## Synchronization behavior

Writes need a connection. Reopening the app, returning to its tab, focusing its window and coming back online reload server data. A continuously visible screen does not receive a live stream. The service worker caches the shell and excludes private API responses. A separate user cannot recover another account's files from the shell. Browser notification permissions and device reminders are device-specific. Avoid simultaneous edits of the same field. This release has no offline write queue or conflict resolution across devices.

## Evidence to collect per release

- Run the backend tests in tests/test_google_sync.py on disposable PostgreSQL. They replace Google's exchange with simulated claims. Run the frontend App tests and the production build.
- Use the real public HTTPS site with an invited test account. Link Google, create a task on a desktop and verify the same user ID on a fresh phone session. Complete the task on mobile. Return to the desktop and check the change. Repeat with a learning stage, achievement, job application, goal, vision image and a fresh browser profile. Confirm a separate account does not see these records.
- Follow [the backup procedure](backup-and-restore.md). Take a verified backup before migrations. Restore to a new isolated database, compare row counts, fingerprints, schema and migrations, and check an image against its stored checksum. Never overwrite the source. Track off-site backups, retention and the last successful restore separately.
- Verify the Worker health response, authenticated requests, asset links and Android signing certificate. Follow [Android installation](../android-app.md) only after the exact launch origin works. Check a real Android installation, restart, reinstall and Google sign-in. A browser simulation cannot establish these results.
