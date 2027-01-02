"""Sign-up and password-reset confirm are rate limited per IP."""

import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from community.services import create_invite

pytestmark = pytest.mark.django_db
API = "/api/v1"
STRONG = "a-Long-unique-passphrase-91"


@pytest.fixture(autouse=True)
def clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def admin(django_user_model):
    return django_user_model.objects.create_user(
        "owner@example.com", STRONG, is_staff=True
    )


def csrf_client(ip="203.0.113.10"):
    client = APIClient(enforce_csrf_checks=True, REMOTE_ADDR=ip)
    token = client.get(f"{API}/auth/csrf").data["csrf_token"]
    client.credentials(HTTP_X_CSRFTOKEN=token)
    return client


def test_signup_locks_after_too_many_attempts(admin):
    _, code = create_invite(created_by=admin)
    client = csrf_client()
    body = {
        "invite_code": "wrong-code",
        "email": "new@example.com",
        "password": STRONG,
        "display_name": "New",
        "timezone": "UTC",
    }
    statuses = [
        client.post(f"{API}/auth/signup", body, format="json").status_code
        for _ in range(10)
    ]
    assert statuses == [400] * 10
    locked = client.post(
        f"{API}/auth/signup", {**body, "invite_code": code}, format="json"
    )
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "too_many_attempts"


def test_password_reset_confirm_is_rate_limited():
    client = csrf_client("203.0.113.11")
    body = {"uid": "x", "token": "y", "password": STRONG}
    for _ in range(10):
        assert (
            client.post(f"{API}/auth/password/reset", body, format="json").status_code
            == 400
        )
    locked = client.post(f"{API}/auth/password/reset", body, format="json")
    assert locked.status_code == 429
    assert locked.json()["error"]["code"] == "too_many_attempts"
