"""Exercise real Django sessions and PostgreSQL with only Google mocked."""

from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pytest
from django.test import Client

from tests.test_attachments import make_user, png
from users.models import GoogleIdentity

pytestmark = pytest.mark.django_db
ROOT = "/api/v1"
GOOGLE = ROOT + "/auth/google"


@pytest.fixture
def owner(settings):
    settings.GOOGLE_LOGIN_CLIENT_ID = "test-client"
    settings.GOOGLE_LOGIN_CLIENT_SECRET = "test-only"
    settings.CSRF_TRUSTED_ORIGINS = ["https://example.test"]
    settings.GOOGLE_LOGIN_REDIRECT_URI = "https://example.test" + GOOGLE + "/callback"
    return make_user("owner@example.com")


def begin(client, intent):
    assert client.get(GOOGLE).json()["enabled"]
    response = client.post(
        GOOGLE + "/start",
        {"intent": intent},
        HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value,
    )
    return parse_qs(urlsplit(response.json()["url"]).query)


def finish(client, query, **changes):
    claims = dict(
        sub="stable-id",
        email="owner@example.com",
        email_verified=True,
        nonce=query["nonce"][0],
    )
    claims.update(changes)
    with patch("api.google_login.exchange", return_value=claims):
        return client.get(
            GOOGLE + "/callback", {"code": "single-use", "state": query["state"][0]}
        ).url


def test_same_profile_after_device_change(owner):
    laptop = Client(enforce_csrf_checks=True)
    assert laptop.login(email=owner.email, password="password")
    assert finish(laptop, begin(laptop, "link")).endswith("google=linked")

    def create(route, **fields):
        response = laptop.post(
            ROOT + "/" + route,
            fields,
            content_type="application/json",
            HTTP_X_CSRFTOKEN=laptop.cookies["csrftoken"].value,
        )
        assert response.status_code == 201, response.content
        return route + "/" + response.json()["id"]

    task = create("tasks", title="Laptop task")
    job = create(
        "applications",
        company="Studio",
        title="Engineer",
        status="interview",
        interview="2027-01-09",
    )
    achievement = create(
        "accomplishments",
        title="Shipped",
        local_date="2027-01-01",
        timezone_name="Africa/Nairobi",
    )
    goal = create("goals", title="Graduate")
    roadmap = create("roadmaps", title="Learning")
    stage = create(
        "roadmap-nodes",
        roadmap=roadmap.split("/")[1],
        node_type="item",
        title="First stage",
        position=0,
    )
    from django.core.files.uploadedfile import SimpleUploadedFile

    image = laptop.post(
        ROOT + "/attachments",
        {"file": SimpleUploadedFile("board.png", png(), "image/png")},
        HTTP_X_CSRFTOKEN=laptop.cookies["csrftoken"].value,
    ).json()["id"]
    board = create("vision", title="My vision", image=image)
    phone = Client(enforce_csrf_checks=True)
    assert finish(phone, begin(phone, "login")).endswith("/today")
    assert phone.get(ROOT + "/me").json()["id"] == str(owner.pk)
    for path in (
        task,
        goal,
        job,
        achievement,
        board,
        stage,
        "attachments/" + image + "/content",
    ):
        assert phone.get(ROOT + "/" + path).status_code == 200
    url = ROOT + "/" + stage
    assert (
        phone.patch(
            url,
            {"state": "completed"},
            content_type="application/json",
            HTTP_X_CSRFTOKEN=phone.cookies["csrftoken"].value,
        ).status_code
        == 200
    )
    assert laptop.get(url).json()["state"] == "completed"
    clean = Client()
    assert finish(clean, begin(clean, "login")).endswith("/today")
    assert clean.get(url).json()["state"] == "completed"
    assert clean.get(ROOT + "/" + task).json()["title"] == "Laptop task"
    assert clean.get(ROOT + "/" + job).json()["interview"] == "2027-01-09"
    assert clean.get(ROOT + "/" + achievement).json()["title"] == "Shipped"
    assert clean.get(ROOT + "/" + board).json()["image"] == image
    other = Client()
    other.force_login(make_user("other@example.com"))
    for path in (
        task,
        goal,
        job,
        achievement,
        board,
        stage,
        "attachments/" + image + "/content",
    ):
        assert other.get(ROOT + "/" + path).status_code == 404


def test_no_implicit_link_or_replay(owner):
    client = Client(enforce_csrf_checks=True)
    assert client.post(GOOGLE + "/start", {"intent": "login"}).status_code == 403
    assert finish(client, begin(client, "login")).endswith("failed")
    client.force_login(owner)
    for change in (
        {"email": "someone@example.com"},
        {"nonce": "wrong"},
        {"email_verified": False},
        {"azp": "another"},
    ):
        assert finish(client, begin(client, "link"), **change).endswith("failed")
    assert not GoogleIdentity.objects.exists()
    query = begin(client, "link")
    assert finish(client, query).endswith("linked")
    assert finish(client, query).endswith("failed")
    assert finish(client, begin(client, "link"), sub="different").endswith("failed")
    owner.is_active = False
    owner.save()
    fresh = Client()
    assert finish(fresh, begin(fresh, "login")).endswith("failed")


def test_disabled_by_default(client, settings):
    settings.GOOGLE_LOGIN_CLIENT_ID = ""
    assert not client.get(GOOGLE).json()["enabled"]
    assert client.post(GOOGLE + "/start").status_code == 503


def test_state_and_expiry_are_checked_before_exchange(owner):
    client = Client()
    client.force_login(owner)
    query = begin(client, "link")
    with patch("api.google_login.exchange") as exchange:
        result = client.get(
            GOOGLE + "/callback", {"code": "unused", "state": "mismatch"}
        )
        assert result.url.endswith("failed")
        query = begin(client, "link")
        session = client.session
        session["google_login"]["expires"] = 0
        session.save()
        result = client.get(
            GOOGLE + "/callback", {"code": "unused", "state": query["state"][0]}
        )
        assert result.url.endswith("failed")
        exchange.assert_not_called()
