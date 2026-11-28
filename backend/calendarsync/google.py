"""A minimal Google OAuth and Calendar v3 client (standard library only).

``TRANSPORT`` performs one HTTP request; tests replace it with an in-memory
fake Google (tests/fake_google.py), so the sync logic is tested end to end
without the network.
"""

import json
import urllib.error
import urllib.parse
import urllib.request

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
API = "https://www.googleapis.com/calendar/v3"
# Only calendars CharityOS itself creates; never the primary calendar.
CALENDAR_SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
SCOPES = ("openid", "email", CALENDAR_SCOPE)
TIMEOUT = 10


class GoogleError(Exception):
    def __init__(self, status, payload=None):
        self.status = status
        self.payload = payload or {}
        error = self.payload.get("error")
        if isinstance(error, dict):
            self.reason = error.get("status") or error.get("message") or ""
        else:
            self.reason = str(error or "")
        super().__init__(f"Google answered {status}: {self.reason}")


def http(method, url, *, form=None, body=None, headers=None, timeout=TIMEOUT):
    """(status, json or None). Raises GoogleError on 4xx/5xx and on network errors (status 0)."""
    data = None
    headers = dict(headers or {})
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310
            raw = response.read()
            return response.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw) if raw else {}
        except ValueError:
            payload = {"error": raw[:200].decode(errors="replace")}
        raise GoogleError(exc.code, payload) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GoogleError(0, {"error": "network"}) from exc


TRANSPORT = http


def call(method, url, **kwargs):
    return TRANSPORT(method, url, **kwargs)
