"""Two-way sync between CharityOS schedule entries and Google Calendar.

CharityOS creates one secondary calendar called "CharityOS" in the user's
Google account and syncs only that calendar (scope ``calendar.app.created``:
it cannot read or change any other calendar). Schedule entries appear there
as events; moving or cancelling an event in Google moves or cancels the
planned block in CharityOS; events created in that calendar in Google are
imported as planned blocks. Calendar changes never touch tasks, focus
sessions or evidence (docs/calendar-integration.md).

Tokens are encrypted at rest (calendarsync/crypto.py).
"""

# ruff: noqa: DJ008
import uuid

from django.conf import settings
from django.db import models


class GoogleCalendarAccount(models.Model):
    class Status(models.TextChoices):
        CONNECTED = "connected", "Connected"
        ERROR = "error", "Needs attention"
        REVOKED = "revoked", "Access removed"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        primary_key=True,
        on_delete=models.CASCADE,
        related_name="google_calendar",
    )
    google_email = models.CharField(max_length=254, blank=True, default="")
    calendar_id = models.CharField(max_length=255, blank=True, default="")
    refresh_token = models.TextField()  # encrypted
    access_token = models.TextField(blank=True, default="")  # encrypted
    access_expires_at = models.DateTimeField(null=True, blank=True)
    sync_token = models.TextField(blank=True, default="")
    import_new_events = models.BooleanField(default=True)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.CONNECTED
    )
    last_sync_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=500, blank=True, default="")
    connected_at = models.DateTimeField(auto_now_add=True)


class CalendarLink(models.Model):
    class State(models.TextChoices):
        PENDING = "pending", "Waiting to send"
        SYNCED = "synced", "In sync"
        CONFLICT = "conflict", "Changed in both places"
        ERROR = "error", "Could not sync"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    entry = models.OneToOneField(
        "scheduling.ScheduleEntry",
        on_delete=models.CASCADE,
        related_name="calendar_link",
    )
    event_id = models.CharField(max_length=1024, blank=True, default="")
    etag = models.CharField(max_length=255, blank=True, default="")
    # The entry version last sent to Google, and the event's own "updated"
    # stamp last applied here: together they tell which side changed.
    pushed_version = models.PositiveIntegerField(default=0)
    remote_updated = models.CharField(max_length=40, blank=True, default="")
    state = models.CharField(max_length=8, choices=State.choices, default=State.PENDING)
    # Both sides of a conflict, kept until the user chooses.
    conflict = models.JSONField(default=dict, blank=True)
    last_error = models.CharField(max_length=500, blank=True, default="")
    deleted_remotely = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("user", "event_id"),
                condition=~models.Q(event_id=""),
                name="calendarsync_one_link_per_event",
            )
        ]
