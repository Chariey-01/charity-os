"""Subtasks, task dependencies, recurring tasks, time tracked per task and
logging work done without the timer."""

import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from execution.models import FocusSession, FocusSessionCorrection
from planning.models import Area, Task
from planning.recurrence import next_due

pytestmark = pytest.mark.django_db
API = "/api/v1"
TZ = ZoneInfo("Africa/Nairobi")


def make_user(email):
    return get_user_model().objects.create_user(
        email, "password", timezone="Africa/Nairobi"
    )


@pytest.fixture
def user():
    return make_user("owner@example.com")


@pytest.fixture
def area(user):
    return Area.objects.create(user=user, name="Learning", slug="learning")


@pytest.fixture
def client(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


@pytest.fixture
def other_client():
    api = APIClient()
    api.force_authenticate(make_user("friend@example.com"))
    return api


def task(client, **extra):
    response = client.post(f"{API}/tasks", {"title": "Task", **extra}, format="json")
    assert response.status_code == 201, response.data
    return response.data


def today():
    return timezone.localtime(timezone.now(), TZ).date()


# --- Subtasks --------------------------------------------------------------------------


def test_subtasks_inherit_and_count(client, area):
    project = client.post(f"{API}/projects", {"name": "FundBridge"}, format="json").data
    parent = task(client, title="Launch", project=project["id"], area=str(area.pk))
    child = task(client, title="Write copy", parent=parent["id"])
    assert str(child["project"]) == str(project["id"]) and str(child["area"]) == str(
        area.pk
    )
    task(client, title="Design", parent=parent["id"])
    client.post(f"{API}/tasks/{child['id']}/complete")
    reloaded = client.get(f"{API}/tasks/{parent['id']}").data
    assert reloaded["subtasks_total"] == 2 and reloaded["subtasks_done"] == 1
    top_level = client.get(f"{API}/tasks?parent=none").data
    assert [row["title"] for row in top_level] == ["Launch"]
    assert len(client.get(f"{API}/tasks?parent={parent['id']}").data) == 2


def test_subtasks_are_one_level_and_owned(client, other_client):
    parent = task(client, title="Parent")
    child = task(client, title="Child", parent=parent["id"])
    deeper = client.post(
        f"{API}/tasks", {"title": "Grandchild", "parent": child["id"]}, format="json"
    )
    assert deeper.status_code == 400
    demote = client.patch(
        f"{API}/tasks/{parent['id']}",
        {"parent": task(client, title="Other")["id"]},
        format="json",
    )
    assert demote.status_code == 400
    itself = client.patch(
        f"{API}/tasks/{parent['id']}", {"parent": parent["id"]}, format="json"
    )
    assert itself.status_code == 400
    theirs = task(other_client, title="Theirs")
    assert (
        client.post(
            f"{API}/tasks", {"title": "X", "parent": theirs["id"]}, format="json"
        ).status_code
        == 400
    )


# --- Dependencies -----------------------------------------------------------------------


def test_dependencies_and_waiting_on(client, other_client):
    a, b, c = task(client, title="A"), task(client, title="B"), task(client, title="C")
    assert (
        client.post(
            f"{API}/tasks/{a['id']}/dependencies",
            {"blocked_by": b["id"]},
            format="json",
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"{API}/tasks/{b['id']}/dependencies",
            {"blocked_by": c["id"]},
            format="json",
        ).status_code
        == 201
    )
    loop = client.post(
        f"{API}/tasks/{c['id']}/dependencies", {"blocked_by": a["id"]}, format="json"
    )
    assert loop.status_code == 400
    assert client.get(f"{API}/tasks/{a['id']}").data["waiting_on"] == 1
    client.post(f"{API}/tasks/{b['id']}/complete")
    assert client.get(f"{API}/tasks/{a['id']}").data["waiting_on"] == 0
    overview = client.get(f"{API}/tasks/{a['id']}/overview").data
    assert overview["waits_for"][0]["title"] == "B"
    assert (
        client.get(f"{API}/tasks/{b['id']}/overview").data["blocks"][0]["title"] == "A"
    )
    theirs = task(other_client, title="Theirs")
    assert (
        client.post(
            f"{API}/tasks/{a['id']}/dependencies",
            {"blocked_by": theirs["id"]},
            format="json",
        ).status_code
        == 400
    )
    assert (
        other_client.post(
            f"{API}/tasks/{a['id']}/dependencies",
            {"blocked_by": theirs["id"]},
            format="json",
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"{API}/tasks/{a['id']}/dependencies",
            {"blocked_by": b["id"], "remove": True},
            format="json",
        ).status_code
        == 204
    )


# --- Recurrence --------------------------------------------------------------------------


def test_completing_a_recurring_task_creates_the_next_occurrence(client):
    first = task(
        client,
        title="Weekly review",
        repeat="weekly",
        due_date=str(today()),
        checklist=[{"text": "Inbox zero", "done": True}],
    )
    assert first["series_id"] and first["occurrence"] == 1
    client.post(f"{API}/tasks/{first['id']}/complete")
    series = Task.objects.filter(series_id=first["series_id"]).order_by("occurrence")
    assert series.count() == 2
    nxt = series.last()
    assert nxt.status == "todo" and nxt.occurrence == 2
    assert nxt.due_date == today() + timedelta(days=7)
    assert nxt.checklist[0]["done"] is False
    # Completing again (idempotent) never makes a third.
    client.post(f"{API}/tasks/{first['id']}/complete")
    assert series.count() == 2
    # Cancelling (skipping) an occurrence also moves the series on.
    client.post(f"{API}/tasks/{nxt.pk}/skip")
    assert Task.objects.filter(series_id=first["series_id"]).count() == 3


def test_recurrence_validation(client):
    assert (
        client.post(
            f"{API}/tasks", {"title": "X", "repeat": "daily"}, format="json"
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{API}/tasks",
            {"title": "X", "repeat": "weekdays", "due_date": str(today())},
            format="json",
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{API}/tasks",
            {"title": "X", "repeat": "hourly", "due_date": str(today())},
            format="json",
        ).status_code
        == 400
    )
    parent = task(client, title="P")
    assert (
        client.post(
            f"{API}/tasks",
            {
                "title": "X",
                "repeat": "daily",
                "due_date": str(today()),
                "parent": parent["id"],
            },
            format="json",
        ).status_code
        == 400
    )


def test_next_due_rules():
    def t(repeat, due, **extra):
        return Task(
            repeat=repeat,
            due_date=due,
            repeat_interval=extra.pop("interval", 1),
            repeat_weekdays=extra.pop("weekdays", []),
            repeat_until=extra.pop("until", None),
            occurrence=extra.pop("occurrence", 1),
        )

    assert next_due(t("daily", date(2026, 1, 1), interval=3), today=date(2026, 1, 1))[
        0
    ] == date(2026, 1, 4)
    # Mon/Wed/Fri from a Friday -> Monday
    assert next_due(
        t("weekdays", date(2026, 1, 2), weekdays=[1, 3, 5]), today=date(2026, 1, 2)
    )[0] == date(2026, 1, 5)
    # The 31st does not drift: Jan 31 -> Feb 28 -> Mar 31
    assert next_due(
        t("monthly", date(2026, 1, 31)),
        today=date(2026, 1, 1),
        anchor=date(2026, 1, 31),
    )[0] == date(2026, 2, 28)
    assert next_due(
        t("monthly", date(2026, 2, 28), occurrence=2),
        today=date(2026, 1, 1),
        anchor=date(2026, 1, 31),
    )[0] == date(2026, 3, 31)
    assert next_due(
        t("yearly", date(2024, 2, 29)), today=date(2024, 3, 1), anchor=date(2024, 2, 29)
    )[0] == date(2025, 2, 28)
    # Finished late: past dates are skipped.
    assert next_due(t("daily", date(2026, 1, 1)), today=date(2026, 1, 10))[0] == date(
        2026, 1, 10
    )
    # Past the last date: no more occurrences.
    assert (
        next_due(
            t("weekly", date(2026, 1, 1), until=date(2026, 1, 5)),
            today=date(2026, 1, 1),
        )
        is None
    )


def test_reopening_retires_an_untouched_next_occurrence(client):
    first = task(client, title="Daily reading", repeat="daily", due_date=str(today()))
    client.post(f"{API}/tasks/{first['id']}/complete")
    nxt = Task.objects.get(series_id=first["series_id"], occurrence=2)
    reopened = client.post(f"{API}/tasks/{first['id']}/reopen")
    assert reopened.status_code == 200, reopened.data
    nxt.refresh_from_db()
    assert nxt.archived_at is not None


def test_reopening_is_refused_when_the_next_occurrence_has_work(client, area):
    first = task(
        client,
        title="Daily reading",
        repeat="daily",
        due_date=str(today()),
        area=str(area.pk),
    )
    client.post(f"{API}/tasks/{first['id']}/complete")
    nxt = Task.objects.get(series_id=first["series_id"], occurrence=2)
    client.post(
        f"{API}/tasks/{nxt.pk}/transition", {"status": "in_progress"}, format="json"
    )
    refused = client.post(f"{API}/tasks/{first['id']}/reopen")
    assert refused.status_code == 400
    assert "next occurrence" in str(refused.data)


def test_overview_lists_the_series(client):
    first = task(client, title="Gym", repeat="daily", due_date=str(today()))
    client.post(f"{API}/tasks/{first['id']}/complete")
    overview = client.get(f"{API}/tasks/{first['id']}/overview").data
    assert [row["occurrence"] for row in overview["series"]] == [2, 1]


# --- Time tracking ------------------------------------------------------------------------


def test_logged_work_counts_once_with_an_audit_record(client, area, user):
    t = task(client, title="Read paper", area=str(area.pk))
    end = timezone.now() - timedelta(hours=2)
    start = end - timedelta(minutes=45)
    logged = client.post(
        f"{API}/sessions/log",
        {
            "id": str(uuid.uuid4()),
            "task": t["id"],
            "started_at": start.isoformat(),
            "ended_at": end.isoformat(),
            "outcome": "Read section 3",
        },
        format="json",
    )
    assert logged.status_code == 201, logged.data
    assert (
        logged.data["status"] == "completed"
        and logged.data["duration_seconds"] == 45 * 60
    )
    assert FocusSessionCorrection.objects.filter(
        session_id=logged.data["id"], reason__startswith="Logged afterwards"
    ).exists()
    overlap = client.post(
        f"{API}/sessions/log",
        {
            "id": str(uuid.uuid4()),
            "task": t["id"],
            "started_at": (start + timedelta(minutes=10)).isoformat(),
            "ended_at": (end + timedelta(minutes=10)).isoformat(),
        },
        format="json",
    )
    assert overlap.status_code == 400 and "overlaps" in str(overlap.data)
    future = client.post(
        f"{API}/sessions/log",
        {
            "id": str(uuid.uuid4()),
            "area": str(area.pk),
            "started_at": timezone.now().isoformat(),
            "ended_at": (timezone.now() + timedelta(hours=1)).isoformat(),
        },
        format="json",
    )
    assert future.status_code == 400
    backwards = client.post(
        f"{API}/sessions/log",
        {
            "id": str(uuid.uuid4()),
            "area": str(area.pk),
            "started_at": end.isoformat(),
            "ended_at": start.isoformat(),
        },
        format="json",
    )
    assert backwards.status_code == 400
    overview = client.get(f"{API}/tasks/{t['id']}/overview").data
    assert (
        overview["time"]["tracked_seconds"] == 45 * 60
        and overview["time"]["sessions"] == 1
    )
    insights = client.get(f"{API}/insights?period=7d").data
    assert insights["totals"]["focus_minutes"] >= 45


def test_logging_needs_a_category(client):
    t = task(client, title="No area")
    end = timezone.now() - timedelta(hours=1)
    response = client.post(
        f"{API}/sessions/log",
        {
            "id": str(uuid.uuid4()),
            "task": t["id"],
            "started_at": (end - timedelta(minutes=5)).isoformat(),
            "ended_at": end.isoformat(),
        },
        format="json",
    )
    assert response.status_code == 400
    assert not FocusSession.objects.exists()


def test_logged_session_is_idempotent(client, area):
    sid = str(uuid.uuid4())
    end = datetime.now(TZ) - timedelta(hours=3)
    body = {
        "id": sid,
        "area": str(area.pk),
        "started_at": (end - timedelta(minutes=20)).isoformat(),
        "ended_at": end.isoformat(),
    }
    assert client.post(f"{API}/sessions/log", body, format="json").status_code == 201
    assert client.post(f"{API}/sessions/log", body, format="json").status_code == 201
    assert FocusSession.objects.count() == 1
