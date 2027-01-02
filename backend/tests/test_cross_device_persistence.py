"""User data lives on the server: a second client sees it, and a restarted
browser keeps the session cookie until it expires.
"""

import json
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from planning.models import Task

PASSWORD = "correct-horse-battery-staple"
pytestmark = pytest.mark.django_db


@pytest.fixture
def owner(django_user_model):
    return django_user_model.objects.create_user(
        "owner@example.com", PASSWORD, timezone="UTC"
    )


def browser():
    """A CSRF-enforcing client, like a separate browser profile."""
    client = APIClient(enforce_csrf_checks=True)
    client.get("/api/v1/auth/csrf")
    return client


def csrf(client):
    return client.cookies["csrftoken"].value


def login(client, email="owner@example.com"):
    return client.post(
        "/api/v1/auth/login",
        {"email": email, "password": PASSWORD},
        format="json",
        HTTP_X_CSRFTOKEN=csrf(client),
    )


def test_session_cookie_survives_a_browser_restart(owner):
    client = browser()
    response = login(client)
    assert response.status_code == 200
    cookie = response.cookies["sessionid"]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Lax"
    # A restart drops cookies without Max-Age/Expires. Ours must persist.
    assert cookie["max-age"] == settings.SESSION_COOKIE_AGE
    assert settings.SESSION_EXPIRE_AT_BROWSER_CLOSE is False

    restarted = APIClient(enforce_csrf_checks=True)
    restarted.cookies["sessionid"] = cookie.value
    restarted.get("/api/v1/auth/csrf")
    me = restarted.get("/api/v1/me")
    assert me.status_code == 200
    assert me.json()["email"] == owner.email


def test_csrf_refresh_after_login_still_allows_writes(owner):
    client = browser()
    assert login(client).status_code == 200
    # Simulate a stale token after the browser sat idle, then refresh.
    client.cookies["csrftoken"] = "stale-token-value-not-valid"
    refused = client.post(
        "/api/v1/tasks",
        {"title": "Should not save"},
        format="json",
        HTTP_X_CSRFTOKEN="stale-token-value-not-valid",
    )
    assert refused.status_code == 403
    assert refused.json()["error"]["code"] == "csrf_failed"
    client.get("/api/v1/auth/csrf")
    created = client.post(
        "/api/v1/tasks",
        {"title": "Saved after CSRF refresh"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf(client),
        HTTP_IDEMPOTENCY_KEY="csrf-refresh-1",
    )
    assert created.status_code == 201
    assert (
        Task.objects.filter(user=owner, title="Saved after CSRF refresh").count() == 1
    )


def test_second_browser_sees_the_same_server_data(owner):
    laptop = browser()
    phone = browser()
    assert login(laptop).status_code == 200
    assert login(phone).status_code == 200

    created = laptop.post(
        "/api/v1/tasks",
        {"title": "Written on the laptop"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf(laptop),
        HTTP_IDEMPOTENCY_KEY="cross-device-1",
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    listed = phone.get("/api/v1/tasks")
    assert listed.status_code == 200
    titles = [row["title"] for row in listed.json()]
    assert "Written on the laptop" in titles
    detail = phone.get(f"/api/v1/tasks/{task_id}")
    assert detail.status_code == 200
    assert detail.json()["title"] == "Written on the laptop"

    patched = phone.patch(
        f"/api/v1/tasks/{task_id}",
        {"title": "Edited on the phone"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf(phone),
    )
    assert patched.status_code == 200
    again = laptop.get(f"/api/v1/tasks/{task_id}")
    assert again.json()["title"] == "Edited on the phone"


def test_another_account_cannot_read_or_write_the_owners_task(owner):
    stranger = get_user_model().objects.create_user(
        "other@example.com", PASSWORD, timezone="UTC"
    )
    owner_client = browser()
    other_client = browser()
    assert login(owner_client).status_code == 200
    assert login(other_client, email=stranger.email).status_code == 200
    created = owner_client.post(
        "/api/v1/tasks",
        {"title": "Private"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf(owner_client),
    )
    task_id = created.json()["id"]
    assert other_client.get(f"/api/v1/tasks/{task_id}").status_code == 404
    stolen = other_client.patch(
        f"/api/v1/tasks/{task_id}",
        {"title": "Hijacked"},
        format="json",
        HTTP_X_CSRFTOKEN=csrf(other_client),
    )
    assert stolen.status_code == 404
    assert Task.objects.get(pk=task_id).title == "Private"


def test_replayed_create_with_the_same_key_does_not_duplicate(owner):
    client = browser()
    assert login(client).status_code == 200
    headers = {
        "HTTP_X_CSRFTOKEN": csrf(client),
        "HTTP_IDEMPOTENCY_KEY": "offline-replay-1",
    }
    first = client.post(
        "/api/v1/tasks", {"title": "Queued offline"}, format="json", **headers
    )
    second = client.post(
        "/api/v1/tasks", {"title": "Queued offline"}, format="json", **headers
    )
    assert first.status_code == 201
    assert second.status_code == 201
    assert second.headers.get("Idempotent-Replayed") == "true"
    assert first.json()["id"] == second.json()["id"]
    assert Task.objects.filter(user=owner, title="Queued offline").count() == 1


def test_unique_email_constraint_rolls_back_the_transaction(django_user_model):
    django_user_model.objects.create_user("dup@example.com", PASSWORD)
    with pytest.raises(IntegrityError), transaction.atomic():
        django_user_model.objects.create_user("DUP@example.com", PASSWORD)
    assert (
        django_user_model.objects.filter(email__iexact="dup@example.com").count() == 1
    )


@pytest.mark.django_db(transaction=True)
def test_live_server_second_client_and_cookie_restart(live_server, owner):
    """Two HTTP clients against a real server, then a cookie-only restart."""

    def opener():
        jar = CookieJar()
        return build_opener(HTTPCookieProcessor(jar)), jar

    def cookie(jar, name):
        for item in jar:
            if item.name == name:
                return item.value
        return ""

    def call(open_, jar, method, path, body=None, extra=None):
        data = None if body is None else json.dumps(body).encode()
        headers = {"Content-Type": "application/json"}
        token = cookie(jar, "csrftoken")
        if token:
            headers["X-CSRFToken"] = token
        if extra:
            headers.update(extra)
        request = Request(
            live_server.url + path, data=data, headers=headers, method=method
        )
        try:
            with open_.open(request) as response:
                raw = response.read()
                payload = json.loads(raw) if raw else None
                return response.status, payload, response.headers
        except HTTPError as error:
            raw = error.read()
            payload = json.loads(raw) if raw else None
            return error.code, payload, error.headers

    laptop, laptop_jar = opener()
    phone, phone_jar = opener()
    call(laptop, laptop_jar, "GET", "/api/v1/auth/csrf")
    call(phone, phone_jar, "GET", "/api/v1/auth/csrf")
    status, _, _ = call(
        laptop,
        laptop_jar,
        "POST",
        "/api/v1/auth/login",
        {"email": owner.email, "password": PASSWORD},
    )
    assert status == 200
    status, _, _ = call(
        phone,
        phone_jar,
        "POST",
        "/api/v1/auth/login",
        {"email": owner.email, "password": PASSWORD},
    )
    assert status == 200

    status, created, _ = call(
        laptop,
        laptop_jar,
        "POST",
        "/api/v1/tasks",
        {"title": "Live laptop task"},
        extra={"Idempotency-Key": "live-1"},
    )
    assert status == 201
    status, listed, _ = call(phone, phone_jar, "GET", "/api/v1/tasks")
    assert status == 200
    assert any(row["id"] == created["id"] for row in listed)

    session_cookie = next(item for item in laptop_jar if item.name == "sessionid")
    restarted, restarted_jar = opener()
    # Browser restart: only the persistent session cookie is restored.
    restarted_jar.set_cookie(session_cookie)
    status, me, _ = call(restarted, restarted_jar, "GET", "/api/v1/me")
    assert status == 200, me
    assert me["email"] == owner.email
    status, listed, _ = call(restarted, restarted_jar, "GET", "/api/v1/tasks")
    assert any(row["title"] == "Live laptop task" for row in listed)
