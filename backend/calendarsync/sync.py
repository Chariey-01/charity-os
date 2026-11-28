"""The sync engine: connect, push CharityOS changes, pull Google changes,
detect and resolve conflicts.

Rules (docs/calendar-integration.md):

* CharityOS edits to a planned block update its event.
* Moving an event in Google moves the planned block, never a task, focus
  session or evidence. Only a block still ``scheduled`` can move; once it has
  started, CharityOS's record wins and the event is put back.
* Deleting an event in Google cancels a planned block that has not started;
  nothing is ever deleted from CharityOS.
* Finishing or skipping a block marks the event (✓ / Skipped) but keeps it.
* When both sides changed since the last sync, both versions are kept and the
  user chooses which planned time to keep.
* Events created in the CharityOS calendar in Google are imported as
  planned blocks (all-day events are left alone: they are dates, not blocks).
* Each event carries the entry's id in private extended properties, so a
  retry never creates a duplicate.
"""

import base64
import hashlib
import logging
import secrets
import threading
from contextlib import contextmanager
from datetime import timedelta
from urllib.parse import urlencode

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from . import crypto, google
from .models import CalendarLink, GoogleCalendarAccount

log = logging.getLogger("charityos.calendar")
_local = threading.local()


@contextmanager
def from_google():
    """Changes made while applying Google's edits must not be pushed back."""
    previous = getattr(_local, "from_google", False)
    _local.from_google = True
    try:
        yield
    finally:
        _local.from_google = previous


def applying_remote():
    return getattr(_local, "from_google", False)


class CalendarNotConfigured(Exception):
    pass


class ConnectError(Exception):
    pass


def configured():
    return bool(
        getattr(settings, "CHARITYOS_GOOGLE_CLIENT_ID", "")
        and getattr(settings, "CHARITYOS_GOOGLE_CLIENT_SECRET", "")
        and getattr(settings, "CHARITYOS_GOOGLE_REDIRECT_URI", "")
    )


def pull_interval():
    return timedelta(
        minutes=int(getattr(settings, "CHARITYOS_CALENDAR_PULL_MINUTES", 60))
    )


# --- OAuth ----------------------------------------------------------------------------


def authorization_url(session):
    if not configured():
        raise CalendarNotConfigured()
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    session["google_oauth"] = {"state": state, "verifier": verifier}
    query = {
        "client_id": settings.CHARITYOS_GOOGLE_CLIENT_ID,
        "redirect_uri": settings.CHARITYOS_GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(google.SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "false",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    return f"{google.AUTH_URL}?{urlencode(query)}"


def complete_connection(*, user, session, code, state):
    pending = session.pop("google_oauth", None)
    if not pending or not secrets.compare_digest(str(state or ""), pending["state"]):
        raise ConnectError(
            "The sign-in with Google expired or did not match. Please try again."
        )
    if not code:
        raise ConnectError("Google did not give access. Nothing was connected.")
    _, tokens = google.call(
        "POST",
        google.TOKEN_URL,
        form={
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": pending["verifier"],
            "client_id": settings.CHARITYOS_GOOGLE_CLIENT_ID,
            "client_secret": settings.CHARITYOS_GOOGLE_CLIENT_SECRET,
            "redirect_uri": settings.CHARITYOS_GOOGLE_REDIRECT_URI,
        },
    )
    granted = set((tokens.get("scope") or "").split())
    if google.CALENDAR_SCOPE not in granted:
        raise ConnectError(
            "CharityOS needs permission to manage the calendar it creates. "
            "Please connect again and leave that box ticked."
        )
    if not tokens.get("refresh_token"):
        raise ConnectError(
            "Google did not grant lasting access. Remove CharityOS under your Google "
            "Account's third-party access, then connect again."
        )
    access = tokens["access_token"]
    email = ""
    try:
        _, info = google.call(
            "GET", google.USERINFO_URL, headers={"Authorization": f"Bearer {access}"}
        )
        email = (info or {}).get("email", "")
    except google.GoogleError:
        email = ""
    existing = GoogleCalendarAccount.objects.filter(user=user).first()
    calendar_id = existing.calendar_id if existing else ""
    account, _ = GoogleCalendarAccount.objects.update_or_create(
        user=user,
        defaults={
            "google_email": email,
            "refresh_token": crypto.encrypt(tokens["refresh_token"]),
            "access_token": crypto.encrypt(access),
            "access_expires_at": timezone.now()
            + timedelta(seconds=int(tokens.get("expires_in", 3600))),
            "status": GoogleCalendarAccount.Status.CONNECTED,
            "last_error": "",
            "calendar_id": calendar_id,
            "sync_token": "",
        },
    )
    ensure_calendar(account)
    queue_existing(account)
    return account


def ensure_calendar(account):
    if account.calendar_id:
        try:
            api(account, "GET", f"/calendars/{_q(account.calendar_id)}")
            return account.calendar_id
        except google.GoogleError as exc:
            if exc.status not in (404, 410):
                raise
    _, created = api(
        account,
        "POST",
        "/calendars",
        body={
            "summary": "CharityOS",
            "description": "Planned activities from CharityOS. Moving or deleting an event here "
            "updates CharityOS; tasks and history are never deleted.",
            "timeZone": account.user.timezone,
        },
    )
    account.calendar_id = created["id"]
    account.sync_token = ""
    account.save(update_fields=("calendar_id", "sync_token"))
    CalendarLink.objects.filter(user=account.user).update(
        event_id="", etag="", state=CalendarLink.State.PENDING, remote_updated=""
    )
    return account.calendar_id


def queue_existing(account):
    """Queue planned blocks from a week ago onwards for the first push."""
    from scheduling.models import ScheduleEntry

    since = timezone.localdate() - timedelta(days=7)
    for entry in ScheduleEntry.objects.filter(
        user=account.user, local_date__gte=since
    ).exclude(status__in=("cancelled", "rescheduled")):
        CalendarLink.objects.get_or_create(user=account.user, entry=entry)


def disconnect(user):
    account = GoogleCalendarAccount.objects.filter(user=user).first()
    if account is None:
        return
    token = crypto.decrypt(account.refresh_token)
    if token:
        try:
            google.call("POST", google.REVOKE_URL, form={"token": token})
        except google.GoogleError:
            log.info("calendar revoke failed; access is removed locally anyway")
    CalendarLink.objects.filter(user=user).delete()
    account.delete()


# --- API calls --------------------------------------------------------------------------


def _q(value):
    from urllib.parse import quote

    return quote(value, safe="")


def _access_token(account, force=False):
    expires = account.access_expires_at
    if (
        not force
        and account.access_token
        and expires
        and expires > timezone.now() + timedelta(seconds=60)
    ):
        return crypto.decrypt(account.access_token)
    refresh = crypto.decrypt(account.refresh_token)
    if not refresh:
        _mark(
            account, GoogleCalendarAccount.Status.REVOKED, "Reconnect Google Calendar."
        )
        raise google.GoogleError(401, {"error": "invalid_grant"})
    try:
        _, tokens = google.call(
            "POST",
            google.TOKEN_URL,
            form={
                "grant_type": "refresh_token",
                "refresh_token": refresh,
                "client_id": settings.CHARITYOS_GOOGLE_CLIENT_ID,
                "client_secret": settings.CHARITYOS_GOOGLE_CLIENT_SECRET,
            },
        )
    except google.GoogleError as exc:
        if exc.status in (400, 401) and "invalid_grant" in str(exc.payload):
            _mark(
                account,
                GoogleCalendarAccount.Status.REVOKED,
                "Google no longer accepts CharityOS's access (it was removed or expired). Reconnect.",
            )
        raise
    account.access_token = crypto.encrypt(tokens["access_token"])
    account.access_expires_at = timezone.now() + timedelta(
        seconds=int(tokens.get("expires_in", 3600))
    )
    account.save(update_fields=("access_token", "access_expires_at"))
    return tokens["access_token"]


def api(account, method, path, *, body=None, params=None, headers=None):
    url = f"{google.API}{path}"
    if params:
        url = f"{url}?{urlencode(params)}"
    for attempt in (0, 1):
        token = _access_token(account, force=attempt == 1)
        try:
            return google.call(
                method,
                url,
                body=body,
                headers={**(headers or {}), "Authorization": f"Bearer {token}"},
            )
        except google.GoogleError as exc:
            if exc.status == 401 and attempt == 0:
                continue
            raise
    raise google.GoogleError(401)


def _mark(account, status, message):
    account.status = status
    account.last_error = message[:500]
    account.save(update_fields=("status", "last_error"))


# --- Mapping ----------------------------------------------------------------------------


def _summary(entry):
    if entry.status in ("completed", "partially_completed"):
        return f"✓ {entry.title}"
    if entry.status == "skipped":
        return f"Skipped: {entry.title}"
    return entry.title


def event_body(entry):
    base = getattr(settings, "CHARITYOS_PUBLIC_URL", "").rstrip("/")
    link = f"{base}/#/schedule?date={entry.local_date.isoformat()}" if base else ""
    description = "\n\n".join(
        part
        for part in (entry.description, f"Open in CharityOS: {link}" if link else "")
        if part
    )
    return {
        "summary": _summary(entry),
        "description": description,
        "start": {
            "dateTime": entry.start_at.isoformat(),
            "timeZone": entry.timezone_name,
        },
        "end": {"dateTime": entry.end_at.isoformat(), "timeZone": entry.timezone_name},
        "extendedProperties": {"private": {"charityosId": str(entry.pk)}},
        "reminders": {"useDefault": False},
    }


def _remote_times(event):
    start = (event.get("start") or {}).get("dateTime")
    end = (event.get("end") or {}).get("dateTime")
    if not start or not end:
        return None
    return parse_datetime(start), parse_datetime(end)


def _remote_title(event, entry=None):
    title = (event.get("summary") or "").strip()
    for prefix in ("✓ ", "Skipped: "):
        if title.startswith(prefix):
            title = title[len(prefix) :]
    return title or (entry.title if entry else "Untitled")


def _side(entry=None, event=None):
    if entry is not None:
        return {
            "title": entry.title,
            "start_at": entry.start_at.isoformat(),
            "end_at": entry.end_at.isoformat(),
        }
    times = _remote_times(event)
    return {
        "title": _remote_title(event),
        "start_at": times[0].isoformat() if times else None,
        "end_at": times[1].isoformat() if times else None,
        "etag": event.get("etag", ""),
        "updated": event.get("updated", ""),
    }


# --- Push -------------------------------------------------------------------------------


def push(account, link):
    entry = link.entry
    calendar = _q(account.calendar_id)
    if entry.status in ("cancelled", "rescheduled"):
        if link.event_id and not link.deleted_remotely:
            try:
                api(
                    account,
                    "DELETE",
                    f"/calendars/{calendar}/events/{_q(link.event_id)}",
                )
            except google.GoogleError as exc:
                if exc.status not in (404, 410):
                    raise
        link.state = CalendarLink.State.SYNCED
        link.pushed_version = entry.version
        link.deleted_remotely = True
        link.last_error = ""
        link.save()
        return link
    if link.deleted_remotely:
        link.state = CalendarLink.State.SYNCED
        link.pushed_version = entry.version
        link.save(update_fields=("state", "pushed_version", "updated_at"))
        return link
    body = event_body(entry)
    if not link.event_id:
        _, event = api(account, "POST", f"/calendars/{calendar}/events", body=body)
    else:
        headers = {"If-Match": link.etag} if link.etag else {}
        try:
            _, event = api(
                account,
                "PATCH",
                f"/calendars/{calendar}/events/{_q(link.event_id)}",
                body=body,
                headers=headers,
            )
        except google.GoogleError as exc:
            if exc.status in (404, 410):
                return _remote_deleted(link)
            if exc.status == 412:
                _, remote = api(
                    account, "GET", f"/calendars/{calendar}/events/{_q(link.event_id)}"
                )
                return _changed_both(link, remote)
            raise
    link.event_id = event["id"]
    link.etag = event.get("etag", "")
    link.remote_updated = event.get("updated", "")
    link.pushed_version = entry.version
    link.state = CalendarLink.State.SYNCED
    link.conflict = {}
    link.last_error = ""
    link.save()
    return link


def _remote_deleted(link):
    from scheduling.services import cancel_entry

    entry = link.entry
    if entry.status == "scheduled":
        with from_google():
            entry = cancel_entry(
                user=entry.user, entry_id=entry.pk, note="Deleted in Google Calendar"
            )
    link.deleted_remotely = True
    link.state = CalendarLink.State.SYNCED
    link.pushed_version = entry.version
    link.save()
    return link


def _changed_both(link, remote):
    if remote.get("status") == "cancelled":
        return _remote_deleted(link)
    link.state = CalendarLink.State.CONFLICT
    link.conflict = {
        "charityos": _side(entry=link.entry),
        "google": _side(event=remote),
        "detected_at": timezone.now().isoformat(),
    }
    link.save()
    _notify_conflict(link)
    return link


def _notify_conflict(link):
    try:
        from community.social import notify

        notify(
            user=link.user,
            kind="calendar",
            title=f"“{link.entry.title}” was changed in CharityOS and in Google Calendar",
            body="Choose which time to keep.",
            link="#/reminders?calendar=conflicts",
        )
    except Exception:  # noqa: BLE001
        log.warning("could not notify about a calendar conflict")


# --- Pull -------------------------------------------------------------------------------


def pull(account):
    calendar = _q(account.calendar_id)
    params = {"showDeleted": "true", "singleEvents": "true", "maxResults": "250"}
    if account.sync_token:
        params["syncToken"] = account.sync_token
    else:
        params["timeMin"] = (timezone.now() - timedelta(days=30)).isoformat()
    changed = 0
    page = None
    while True:
        query = dict(params, **({"pageToken": page} if page else {}))
        try:
            _, data = api(account, "GET", f"/calendars/{calendar}/events", params=query)
        except google.GoogleError as exc:
            if exc.status == 410 and account.sync_token:
                account.sync_token = ""
                account.save(update_fields=("sync_token",))
                return pull(account)
            raise
        for event in data.get("items", []):
            changed += 1 if apply_remote(account, event) else 0
        page = data.get("nextPageToken")
        if not page:
            account.sync_token = data.get("nextSyncToken", account.sync_token)
            account.save(update_fields=("sync_token",))
            return changed


@transaction.atomic
def apply_remote(account, event):
    """Apply one event from Google. Returns True when CharityOS changed."""
    from scheduling.models import ScheduleEntry
    from scheduling.services import create_entry, update_entry

    user = account.user
    link = (
        CalendarLink.objects.select_for_update()
        .select_related("entry")
        .filter(user=user, event_id=event["id"])
        .first()
    )
    if link is None:
        private = (event.get("extendedProperties") or {}).get("private") or {}
        entry_id = private.get("charityosId")
        if entry_id:
            link = (
                CalendarLink.objects.select_for_update()
                .filter(user=user, entry_id=entry_id)
                .first()
            )
            if link is not None and not link.event_id:
                link.event_id = event["id"]
                link.save(update_fields=("event_id", "updated_at"))
            elif link is None:
                return (
                    False  # an entry from another account or one that no longer exists
                )
    if link is None:
        if event.get("status") == "cancelled" or not account.import_new_events:
            return False
        times = _remote_times(event)
        if times is None:
            return False  # all-day: a date, not a planned block
        with from_google():
            entry = create_entry(
                user=user,
                title=_remote_title(event)[:200],
                start_at=times[0],
                end_at=times[1],
                timezone_name=(event.get("start") or {}).get("timeZone")
                or user.timezone,
                description=(event.get("description") or "")[:2000],
                allow_overlap=True,
            )
        CalendarLink.objects.create(
            user=user,
            entry=entry,
            event_id=event["id"],
            etag=event.get("etag", ""),
            remote_updated=event.get("updated", ""),
            pushed_version=entry.version,
            state=CalendarLink.State.PENDING,  # push once to add the CharityOS id
        )
        return True
    entry = link.entry
    if event.get("status") == "cancelled":
        if link.deleted_remotely:
            return False
        _remote_deleted(link)
        return True
    if event.get("updated") and event.get("updated") == link.remote_updated:
        return False
    times = _remote_times(event)
    title = _remote_title(event, entry)
    same = (
        times is not None
        and times == (entry.start_at, entry.end_at)
        and title == entry.title
    )
    link.etag = event.get("etag", link.etag)
    link.remote_updated = event.get("updated", link.remote_updated)
    if same or times is None:
        link.save(update_fields=("etag", "remote_updated", "updated_at"))
        return False
    if (
        link.state == CalendarLink.State.CONFLICT
        or entry.version != link.pushed_version
    ):
        _changed_both(link, event)
        return False
    if entry.status != ScheduleEntry.Status.SCHEDULED:
        # It already started or finished: CharityOS's record stands, and the
        # event is put back to match it on the next push.
        link.state = CalendarLink.State.PENDING
        link.last_error = (
            "This activity had already started, so CharityOS kept its time."
        )
        link.save()
        return False
    with from_google():
        entry = update_entry(
            user=user,
            entry_id=entry.pk,
            changes={"start_at": times[0], "end_at": times[1], "title": title[:200]},
            allow_overlap=True,
        )
    link.pushed_version = entry.version
    link.state = CalendarLink.State.SYNCED
    link.last_error = ""
    link.save()
    return True


# --- Conflicts --------------------------------------------------------------------------


@transaction.atomic
def resolve(*, user, link_id, keep):
    from scheduling.services import update_entry

    link = (
        CalendarLink.objects.select_for_update()
        .select_related("entry")
        .get(pk=link_id, user=user)
    )
    if link.state != CalendarLink.State.CONFLICT:
        return link
    google_side = link.conflict.get("google") or {}
    if (
        keep == "google"
        and link.entry.status == "scheduled"
        and google_side.get("start_at")
    ):
        with from_google():
            entry = update_entry(
                user=user,
                entry_id=link.entry_id,
                changes={
                    "start_at": parse_datetime(google_side["start_at"]),
                    "end_at": parse_datetime(google_side["end_at"]),
                    "title": google_side.get("title") or link.entry.title,
                },
                allow_overlap=True,
            )
        link.pushed_version = entry.version
        link.state = CalendarLink.State.SYNCED
    elif keep in ("charityos", "google"):
        # Keep CharityOS's time: overwrite the event, accepting Google's
        # current version as the one being replaced.
        link.etag = google_side.get("etag", "")
        link.state = CalendarLink.State.PENDING
    else:
        raise ValueError(keep)
    link.conflict = {}
    link.save()
    return link


# --- Running a sync ---------------------------------------------------------------------


def sync_account(account, *, pull_remote=True, limit=100):
    """Push pending changes, then pull Google's. Records the outcome."""
    if account.status == GoogleCalendarAccount.Status.REVOKED:
        return {"pushed": 0, "pulled": 0, "error": account.last_error}
    pushed = pulled = 0
    try:
        ensure_calendar(account)
        for link in (
            CalendarLink.objects.filter(
                user=account.user, state=CalendarLink.State.PENDING
            )
            .select_related("entry")
            .order_by("updated_at")[:limit]
        ):
            try:
                push(account, link)
                pushed += 1
            except google.GoogleError as exc:
                if exc.status in (0, 401, 429) or exc.status >= 500:
                    raise
                link.state = CalendarLink.State.ERROR
                link.last_error = f"Google refused this event ({exc.status})."
                link.save(update_fields=("state", "last_error", "updated_at"))
        if pull_remote:
            pulled = pull(account)
        account.status = GoogleCalendarAccount.Status.CONNECTED
        account.last_error = ""
        account.last_sync_at = timezone.now()
        account.save(update_fields=("status", "last_error", "last_sync_at"))
        return {"pushed": pushed, "pulled": pulled, "error": ""}
    except google.GoogleError as exc:
        account.refresh_from_db()
        if account.status != GoogleCalendarAccount.Status.REVOKED:
            message = (
                "Google Calendar could not be reached. CharityOS will try again."
                if exc.status in (0, 429) or exc.status >= 500
                else f"Google Calendar answered with an error ({exc.status})."
            )
            _mark(account, GoogleCalendarAccount.Status.ERROR, message)
        log.warning("calendar sync failed", extra={"status": exc.status})
        return {"pushed": pushed, "pulled": pulled, "error": account.last_error}


def due_accounts(now=None):
    now = now or timezone.now()
    stale = now - pull_interval()
    pending_users = CalendarLink.objects.filter(
        state=CalendarLink.State.PENDING
    ).values_list("user_id", flat=True)
    return GoogleCalendarAccount.objects.exclude(
        status=GoogleCalendarAccount.Status.REVOKED
    ).filter(
        Q(last_sync_at__isnull=True)
        | Q(last_sync_at__lte=stale)
        | Q(user_id__in=pending_users)
    )


def run_due(now=None, budget=20):
    """Called by the scheduler: sync accounts that have work or are stale."""
    results = 0
    for account in due_accounts(now)[:budget]:
        sync_account(account)
        results += 1
    return results


def next_sync_due(now=None):
    """When the scheduler should next call, for calendar work alone."""
    now = now or timezone.now()
    if CalendarLink.objects.filter(state=CalendarLink.State.PENDING).exists():
        return now
    last = (
        GoogleCalendarAccount.objects.exclude(
            status=GoogleCalendarAccount.Status.REVOKED
        )
        .order_by("last_sync_at")
        .values_list("last_sync_at", flat=True)
        .first()
    )
    if last is None and not GoogleCalendarAccount.objects.exists():
        return None
    return (last or now) + pull_interval()


def status(user):
    account = GoogleCalendarAccount.objects.filter(user=user).first()
    links = CalendarLink.objects.filter(user=user)
    return {
        "configured": configured(),
        "connected": account is not None
        and account.status != GoogleCalendarAccount.Status.REVOKED,
        "status": account.status if account else None,
        "google_email": account.google_email if account else "",
        "import_new_events": account.import_new_events if account else True,
        "last_sync_at": account.last_sync_at if account else None,
        "last_error": account.last_error if account else "",
        "pending": links.filter(state=CalendarLink.State.PENDING).count(),
        "errors": links.filter(state=CalendarLink.State.ERROR).count(),
        "conflicts": [
            {
                "id": str(link.pk),
                "entry": str(link.entry_id),
                "title": link.entry.title,
                **link.conflict,
            }
            for link in links.filter(state=CalendarLink.State.CONFLICT).select_related(
                "entry"
            )
        ],
        "pull_minutes": int(pull_interval().total_seconds() // 60),
    }


def stale_for_open(account, now=None):
    now = now or timezone.now()
    return account.last_sync_at is None or account.last_sync_at < now - timedelta(
        minutes=2
    )
