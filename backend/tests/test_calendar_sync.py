"""Google Calendar two-way sync against an in-memory Google."""

from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from calendarsync import crypto, google, sync
from calendarsync.models import CalendarLink, GoogleCalendarAccount
from scheduling.models import ScheduleEntry
from scheduling.services import cancel_entry, complete_entry, create_entry, update_entry
from tests.fake_google import FakeGoogle

pytestmark = pytest.mark.django_db
API = "/api/v1"
GOOGLE = {
    "CHARITYOS_GOOGLE_CLIENT_ID": "client-id",
    "CHARITYOS_GOOGLE_CLIENT_SECRET": "client-secret",
    "CHARITYOS_GOOGLE_REDIRECT_URI": "https://charityos.example/api/v1/calendar/google/callback",
}


@pytest.fixture
def fake(monkeypatch):
    server = FakeGoogle()
    monkeypatch.setattr(google, "TRANSPORT", server)
    return server


@pytest.fixture
def user():
    return get_user_model().objects.create_user(
        "owner@example.com", "pw", timezone="Africa/Nairobi"
    )


@pytest.fixture
def client(user):
    api = APIClient()
    api.force_login(user)
    return api


def connect(client, fake):
    with override_settings(**GOOGLE):
        auth = client.post(f"{API}/calendar/google/connect").data["auth_url"]
        query = parse_qs(urlparse(auth).query)
        assert query["scope"][0].split() == ["openid", "email", google.CALENDAR_SCOPE]
        assert query["code_challenge_method"] == ["S256"] and query["access_type"] == [
            "offline"
        ]
        response = client.get(
            f"{API}/calendar/google/callback",
            {"code": "auth-code", "state": query["state"][0]},
        )
    return response


def at(hours, minutes=0):
    base = timezone.now().replace(minute=0, second=0, microsecond=0) + timedelta(days=1)
    return base + timedelta(hours=hours, minutes=minutes)


def entry(user, title="Study", start=9, length=1):
    return create_entry(
        user=user,
        title=title,
        start_at=at(start),
        end_at=at(start + length),
        timezone_name="Africa/Nairobi",
    )


def test_not_configured_is_explained(client):
    response = client.post(f"{API}/calendar/google/connect")
    assert response.status_code == 503
    assert response.data["error"]["code"] == "calendar_not_configured"
    assert client.get(f"{API}/calendar/google").data["configured"] is False


def test_connect_creates_a_dedicated_calendar_and_pushes_existing_blocks(
    client, fake, user
):
    existing = entry(user, "Morning study")
    response = connect(client, fake)
    assert response.status_code == 302 and response["Location"].endswith(
        "calendar=connected"
    )
    account = GoogleCalendarAccount.objects.get(user=user)
    assert account.google_email == "charity@gmail.example"
    assert account.refresh_token != "refresh-secret"  # encrypted at rest
    assert crypto.decrypt(account.refresh_token) == "refresh-secret"
    assert fake.calendars[account.calendar_id]["summary"] == "CharityOS"
    events = fake.live_events()
    assert [e["summary"] for e in events] == ["Morning study"]
    assert events[0]["extendedProperties"]["private"]["charityosId"] == str(existing.pk)
    assert CalendarLink.objects.get(entry=existing).state == "synced"


def test_state_mismatch_and_missing_scope_are_refused(client, fake, user):
    with override_settings(**GOOGLE):
        client.post(f"{API}/calendar/google/connect")
        bad = client.get(
            f"{API}/calendar/google/callback", {"code": "x", "state": "forged"}
        )
    assert bad["Location"].endswith("calendar=failed")
    assert not GoogleCalendarAccount.objects.exists()
    fake.grant_scope = False
    assert connect(client, fake)["Location"].endswith("calendar=failed")
    fake.grant_scope, fake.give_refresh = True, False
    assert connect(client, fake)["Location"].endswith("calendar=failed")
    with override_settings(**GOOGLE):
        declined = client.get(
            f"{API}/calendar/google/callback", {"error": "access_denied"}
        )
    assert declined["Location"].endswith("calendar=declined")


def test_charityos_edits_update_cancel_and_mark_events(client, fake, user):
    connect(client, fake)
    block = entry(user, "Deep work")
    sync.sync_account(GoogleCalendarAccount.objects.get(user=user))
    link = CalendarLink.objects.get(entry=block)
    event = fake.events[(fake.only_calendar(), link.event_id)]
    update_entry(
        user=user, entry_id=block.pk, changes={"start_at": at(10), "end_at": at(12)}
    )
    sync.sync_account(GoogleCalendarAccount.objects.get(user=user))
    assert event["start"]["dateTime"] == at(10).isoformat()
    other = entry(user, "Gym", start=18)
    sync.sync_account(GoogleCalendarAccount.objects.get(user=user))
    cancel_entry(user=user, entry_id=other.pk)
    sync.sync_account(GoogleCalendarAccount.objects.get(user=user))
    assert [e["summary"] for e in fake.live_events()] == ["Deep work"]
    complete_entry(user=user, entry_id=block.pk, actual_minutes=90)
    sync.sync_account(GoogleCalendarAccount.objects.get(user=user))
    assert fake.live_events()[0]["summary"] == "✓ Deep work"


def test_moving_an_event_in_google_moves_the_planned_block_only(client, fake, user):
    connect(client, fake)
    block = entry(user, "Read")
    account = GoogleCalendarAccount.objects.get(user=user)
    sync.sync_account(account)
    link = CalendarLink.objects.get(entry=block)
    fake.user_edits(
        fake.only_calendar(),
        link.event_id,
        start=at(14).isoformat(),
        end=at(15, 30).isoformat(),
        summary="Read papers",
    )
    result = sync.sync_account(account)
    assert result["pulled"] == 1
    block.refresh_from_db()
    assert (block.start_at, block.end_at, block.title) == (
        at(14),
        at(15, 30),
        "Read papers",
    )
    # No echo: applying Google's change does not queue a push back.
    assert CalendarLink.objects.get(entry=block).state == "synced"
    assert sync.sync_account(account) == {"pushed": 0, "pulled": 0, "error": ""}


def test_deleting_an_event_in_google_cancels_but_never_deletes(client, fake, user):
    connect(client, fake)
    block = entry(user, "Call")
    account = GoogleCalendarAccount.objects.get(user=user)
    sync.sync_account(account)
    fake.user_deletes(
        fake.only_calendar(), CalendarLink.objects.get(entry=block).event_id
    )
    sync.sync_account(account)
    block.refresh_from_db()
    assert block.status == "cancelled" and "Google Calendar" in block.notes
    assert ScheduleEntry.objects.filter(pk=block.pk).exists()


def test_events_created_in_google_are_imported(client, fake, user):
    connect(client, fake)
    account = GoogleCalendarAccount.objects.get(user=user)
    calendar = fake.only_calendar()
    fake.user_creates(calendar, "Dentist", at(16).isoformat(), at(17).isoformat())
    fake.user_creates(calendar, "Holiday", "2026-12-24", "2026-12-26", all_day=True)
    sync.sync_account(account)
    imported = ScheduleEntry.objects.get(title="Dentist")
    assert imported.start_at == at(16) and imported.status == "scheduled"
    assert not ScheduleEntry.objects.filter(title="Holiday").exists()
    # The import is stamped with its CharityOS id on the next push.
    sync.sync_account(account)
    link = CalendarLink.objects.get(entry=imported)
    assert fake.events[(calendar, link.event_id)]["extendedProperties"]["private"][
        "charityosId"
    ] == str(imported.pk)
    # Turning imports off leaves new Google events alone.
    client.post(
        f"{API}/calendar/google/settings", {"import_new_events": False}, format="json"
    )
    fake.user_creates(calendar, "Not imported", at(19).isoformat(), at(20).isoformat())
    sync.sync_account(GoogleCalendarAccount.objects.get(user=user))
    assert not ScheduleEntry.objects.filter(title="Not imported").exists()


def test_changes_on_both_sides_become_a_conflict_the_user_resolves(client, fake, user):
    connect(client, fake)
    block = entry(user, "Write")
    account = GoogleCalendarAccount.objects.get(user=user)
    sync.sync_account(account)
    link = CalendarLink.objects.get(entry=block)
    fake.user_edits(
        fake.only_calendar(),
        link.event_id,
        start=at(13).isoformat(),
        end=at(14).isoformat(),
    )
    with sync.from_google():  # a CharityOS edit not yet pushed
        update_entry(
            user=user, entry_id=block.pk, changes={"start_at": at(11), "end_at": at(12)}
        )
    CalendarLink.objects.filter(pk=link.pk).update(state="pending")
    sync.sync_account(account)
    link.refresh_from_db()
    assert link.state == "conflict"
    assert link.conflict["charityos"]["start_at"] == at(11).isoformat()
    assert link.conflict["google"]["start_at"] == at(13).isoformat()
    status = client.get(f"{API}/calendar/google").data
    assert status["conflicts"][0]["title"] == "Write"
    from community.models import Notification

    assert Notification.objects.filter(user=user, kind="calendar").exists()
    resolved = client.post(
        f"{API}/calendar/google/conflicts/{link.pk}/resolve",
        {"keep": "google"},
        format="json",
    )
    assert resolved.status_code == 200 and resolved.data["conflicts"] == []
    block.refresh_from_db()
    assert block.start_at == at(13)


def test_keeping_charityos_overwrites_google(client, fake, user):
    connect(client, fake)
    block = entry(user, "Plan")
    account = GoogleCalendarAccount.objects.get(user=user)
    sync.sync_account(account)
    link = CalendarLink.objects.get(entry=block)
    fake.user_edits(
        fake.only_calendar(),
        link.event_id,
        start=at(15).isoformat(),
        end=at(16).isoformat(),
    )
    with sync.from_google():
        update_entry(
            user=user, entry_id=block.pk, changes={"start_at": at(8), "end_at": at(9)}
        )
    CalendarLink.objects.filter(pk=link.pk).update(state="pending")
    sync.sync_account(account)
    client.post(
        f"{API}/calendar/google/conflicts/{link.pk}/resolve",
        {"keep": "charityos"},
        format="json",
    )
    assert (
        fake.events[(fake.only_calendar(), link.event_id)]["start"]["dateTime"]
        == at(8).isoformat()
    )
    assert CalendarLink.objects.get(pk=link.pk).state == "synced"


def test_a_started_block_keeps_its_time(client, fake, user):
    from scheduling.services import start_entry

    connect(client, fake)
    block = entry(user, "Focus")
    account = GoogleCalendarAccount.objects.get(user=user)
    sync.sync_account(account)
    start_entry(user=user, entry_id=block.pk)
    sync.sync_account(account)
    link = CalendarLink.objects.get(entry=block)
    fake.user_edits(
        fake.only_calendar(),
        link.event_id,
        start=at(20).isoformat(),
        end=at(21).isoformat(),
    )
    sync.sync_account(account)  # pull: keeps CharityOS, queues a push back
    sync.sync_account(account)  # push: Google matches CharityOS again
    block.refresh_from_db()
    assert block.start_at == at(9)
    assert (
        fake.events[(fake.only_calendar(), link.event_id)]["start"]["dateTime"]
        == at(9).isoformat()
    )


def test_expired_access_is_refreshed_and_revoked_access_is_reported(client, fake, user):
    connect(client, fake)
    account = GoogleCalendarAccount.objects.get(user=user)
    account.access_expires_at = timezone.now() - timedelta(minutes=1)
    account.save()
    entry(user, "After refresh")
    assert sync.sync_account(account)["error"] == ""
    fake.refresh_valid = False
    account.access_expires_at = timezone.now() - timedelta(minutes=1)
    account.save()
    result = sync.sync_account(account)
    account.refresh_from_db()
    assert account.status == "revoked" and "Reconnect" in account.last_error
    assert result["error"]
    assert client.post(f"{API}/calendar/google/sync").status_code == 400


def test_outages_keep_changes_queued(client, fake, user):
    connect(client, fake)
    account = GoogleCalendarAccount.objects.get(user=user)
    block = entry(user, "Queued")
    fake.fail_next = 503
    result = sync.sync_account(account)
    assert "try again" in result["error"]
    assert CalendarLink.objects.get(entry=block).state == "pending"
    assert (
        sync.sync_account(GoogleCalendarAccount.objects.get(user=user))["error"] == ""
    )
    assert CalendarLink.objects.get(entry=block).state == "synced"


def test_expired_sync_token_triggers_full_resync(client, fake, user):
    connect(client, fake)
    account = GoogleCalendarAccount.objects.get(user=user)
    account.sync_token = "-5"
    account.save()
    assert sync.sync_account(account)["error"] == ""
    account.refresh_from_db()
    assert account.sync_token and account.sync_token != "-5"


def test_disconnect_revokes_and_forgets(client, fake, user):
    connect(client, fake)
    entry(user, "x")
    response = client.post(f"{API}/calendar/google/disconnect")
    assert response.data["connected"] is False
    assert fake.revoked == ["refresh-secret"]
    assert (
        not CalendarLink.objects.exists() and not GoogleCalendarAccount.objects.exists()
    )
    assert ScheduleEntry.objects.filter(title="x").exists()


def test_scheduler_includes_calendar_work(client, fake, user, settings):
    settings.CHARITYOS_CRON_SECRET = "s" * 40
    connect(client, fake)
    entry(user, "Pending")
    CalendarLink.objects.update(state="pending")
    response = APIClient().post(
        f"{API}/internal/reminders/dispatch", HTTP_X_CHARITYOS_CRON_SECRET="s" * 40
    )
    assert response.status_code == 200 and response.data["calendars_synced"] == 1
    assert CalendarLink.objects.get().state == "synced"


def test_users_never_see_each_others_conflicts(client, fake, user):
    connect(client, fake)
    other = get_user_model().objects.create_user(
        "other@example.com", "pw", timezone="UTC"
    )
    block = entry(user, "Mine")
    link = CalendarLink.objects.get(entry=block)
    stranger = APIClient()
    stranger.force_login(other)
    assert (
        stranger.post(
            f"{API}/calendar/google/conflicts/{link.pk}/resolve",
            {"keep": "google"},
            format="json",
        ).status_code
        == 404
    )
    assert stranger.get(f"{API}/calendar/google").data["connected"] is False


def test_saving_a_block_pushes_immediately_after_commit(
    client, fake, user, django_capture_on_commit_callbacks
):
    connect(client, fake)
    with django_capture_on_commit_callbacks(execute=True):
        block = entry(user, "Right away")
    assert CalendarLink.objects.get(entry=block).state == "synced"
    assert "Right away" in [e["summary"] for e in fake.live_events()]
    fake.fail_next = 0  # offline: saving still succeeds, the scheduler retries
    with django_capture_on_commit_callbacks(execute=True):
        later = entry(user, "Offline", start=12)
    assert CalendarLink.objects.get(entry=later).state == "pending"
