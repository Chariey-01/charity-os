"""An in-memory Google OAuth + Calendar v3 server for tests.

Implements just what calendarsync uses: token exchange and refresh,
userinfo, revoke, calendar create/get, and events insert/patch (with
If-Match), get, delete and list (with syncToken and showDeleted).
"""

import itertools
import json
from urllib.parse import parse_qs, unquote, urlparse

from calendarsync import google


class FakeGoogle:
    def __init__(self):
        self.calendars = {}
        self.events = {}  # (calendar, id) -> event
        self.changes = []  # (sequence, calendar, id)
        self.counter = itertools.count(1)
        self.sequence = 0
        self.refresh_valid = True
        self.grant_scope = True
        self.give_refresh = True
        self.revoked = []
        self.fail_next = None
        self.requests = []

    # -- helpers used by tests -------------------------------------------------
    def _touch(self, calendar, event_id):
        self.sequence += 1
        event = self.events[(calendar, event_id)]
        event["etag"] = f'"{self.sequence}"'
        event["updated"] = f"2026-01-01T00:00:00.{self.sequence:06d}Z"
        self.changes.append((self.sequence, calendar, event_id))

    def user_edits(self, calendar, event_id, **fields):
        event = self.events[(calendar, event_id)]
        for key, value in fields.items():
            if key in ("start", "end"):
                event[key] = {"dateTime": value, "timeZone": "Africa/Nairobi"}
            else:
                event[key] = value
        self._touch(calendar, event_id)

    def user_creates(self, calendar, summary, start, end, all_day=False):
        event_id = f"user{next(self.counter)}"
        if all_day:
            event = {
                "id": event_id,
                "summary": summary,
                "start": {"date": start},
                "end": {"date": end},
            }
        else:
            event = {
                "id": event_id,
                "summary": summary,
                "start": {"dateTime": start, "timeZone": "Africa/Nairobi"},
                "end": {"dateTime": end, "timeZone": "Africa/Nairobi"},
            }
        event["status"] = "confirmed"
        self.events[(calendar, event_id)] = event
        self._touch(calendar, event_id)
        return event_id

    def user_deletes(self, calendar, event_id):
        self.events[(calendar, event_id)]["status"] = "cancelled"
        self._touch(calendar, event_id)

    def only_calendar(self):
        return next(iter(self.calendars))

    def live_events(self, calendar=None):
        calendar = calendar or self.only_calendar()
        return [
            e
            for (c, _), e in self.events.items()
            if c == calendar and e.get("status") != "cancelled"
        ]

    # -- transport --------------------------------------------------------------
    def __call__(self, method, url, *, form=None, body=None, headers=None, timeout=10):
        self.requests.append((method, url))
        if self.fail_next is not None:
            status, self.fail_next = self.fail_next, None
            raise google.GoogleError(status, {"error": "simulated"})
        parsed = urlparse(url)
        query = {k: v[0] for k, v in parse_qs(parsed.query).items()}
        if url.startswith(google.TOKEN_URL):
            return self._token(form)
        if url.startswith(google.REVOKE_URL):
            self.revoked.append(form["token"])
            return 200, None
        if url.startswith(google.USERINFO_URL):
            return 200, {"email": "charity@gmail.example"}
        path = unquote(parsed.path).replace("/calendar/v3", "")
        parts = [p for p in path.split("/") if p]
        if parts == ["calendars"] and method == "POST":
            cid = f"cal{next(self.counter)}@group.calendar.google.com"
            self.calendars[cid] = dict(body, id=cid)
            return 200, self.calendars[cid]
        calendar = parts[1]
        if calendar not in self.calendars:
            raise google.GoogleError(404, {"error": "notFound"})
        if len(parts) == 2:
            return 200, self.calendars[calendar]
        if len(parts) == 3:
            if method == "POST":
                event_id = f"evt{next(self.counter)}"
                self.events[(calendar, event_id)] = json.loads(json.dumps(body)) | {
                    "id": event_id,
                    "status": "confirmed",
                }
                self._touch(calendar, event_id)
                return 200, self.events[(calendar, event_id)]
            return self._list(calendar, query)
        event_id = parts[3]
        event = self.events.get((calendar, event_id))
        if event is None:
            raise google.GoogleError(404, {"error": "notFound"})
        if method == "GET":
            return 200, event
        if method == "DELETE":
            if event.get("status") == "cancelled":
                raise google.GoogleError(410, {"error": "deleted"})
            event["status"] = "cancelled"
            self._touch(calendar, event_id)
            return 204, None
        if method == "PATCH":
            if event.get("status") == "cancelled":
                raise google.GoogleError(404, {"error": "notFound"})
            match = (headers or {}).get("If-Match")
            if match and match != event["etag"]:
                raise google.GoogleError(412, {"error": "conditionNotMet"})
            event.update(json.loads(json.dumps(body)))
            self._touch(calendar, event_id)
            return 200, event
        raise AssertionError((method, url))

    def _token(self, form):
        if form["grant_type"] == "refresh_token":
            if not self.refresh_valid:
                raise google.GoogleError(400, {"error": "invalid_grant"})
            return 200, {
                "access_token": f"access{next(self.counter)}",
                "expires_in": 3600,
            }
        tokens = {
            "access_token": "access0",
            "expires_in": 3600,
            "scope": "openid email"
            + (f" {google.CALENDAR_SCOPE}" if self.grant_scope else ""),
        }
        if self.give_refresh:
            tokens["refresh_token"] = "refresh-secret"
        return 200, tokens

    def _list(self, calendar, query):
        since = int(query["syncToken"]) if "syncToken" in query else 0
        if "syncToken" in query and since < 0:
            raise google.GoogleError(410, {"error": "fullSyncRequired"})
        ids = []
        for seq, cal, event_id in self.changes:
            if cal == calendar and seq > since and event_id not in ids:
                ids.append(event_id)
        items = [self.events[(calendar, event_id)] for event_id in ids]
        return 200, {
            "items": json.loads(json.dumps(items)),
            "nextSyncToken": str(self.sequence),
        }
