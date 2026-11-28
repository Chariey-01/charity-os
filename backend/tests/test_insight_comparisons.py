"""Period comparisons, lifetime by year, competency overview and Direction's
blockers, stalled work and dependency waits."""

from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from growth.models import Goal
from planning.models import PlanningEvent, Task

pytestmark = pytest.mark.django_db
API = "/api/v1"
TZ = ZoneInfo("Africa/Nairobi")


@pytest.fixture
def user():
    return get_user_model().objects.create_user(
        "owner@example.com", "pw", timezone="Africa/Nairobi"
    )


@pytest.fixture
def client(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


def complete(client, title, days_ago=0):
    task = client.post(f"{API}/tasks", {"title": title}, format="json").data
    client.post(f"{API}/tasks/{task['id']}/complete")
    if days_ago:
        PlanningEvent.objects.filter(task_id=task["id"], event_type="completed").update(
            created_at=timezone.now() - timedelta(days=days_ago)
        )
    return task


def test_compare_previous_and_last_year(client, user):
    complete(client, "Now 1")
    complete(client, "Now 2")
    complete(client, "Last week", days_ago=7)
    complete(client, "Last year", days_ago=365)
    data = client.get(f"{API}/insights/compare?kind=7d").data
    assert data["current"]["execution"]["tasks_completed"] == 2
    assert data["previous"]["execution"]["tasks_completed"] == 1
    assert data["last_year"]["execution"]["tasks_completed"] == 1
    row = data["vs_previous"]["execution.tasks_completed"]
    assert row == {"current": 2, "other": 1, "change": 1, "percent": 100}
    assert data["vs_last_year"]["execution.tasks_completed"]["change"] == 1
    month = client.get(f"{API}/insights/compare?kind=month").data
    assert month["in_progress"] in (True, False)
    assert client.get(f"{API}/insights/compare?kind=decade").status_code == 400


def test_lifetime_has_every_year_and_totals(client, user):
    user.date_joined = timezone.now() - timedelta(days=800)
    user.save()
    complete(client, "Old", days_ago=400)
    complete(client, "New")
    data = client.get(f"{API}/insights/lifetime").data
    years = [row["year"] for row in data["years"]]
    assert years == list(range(years[0], timezone.now().astimezone(TZ).year + 1))
    assert len(years) >= 2
    assert data["totals"]["tasks_completed"] == 2


def test_competency_overview(client):
    roadmap = client.post(f"{API}/roadmaps", {"title": "AI"}, format="json").data
    node = client.post(
        f"{API}/roadmap-nodes",
        {"roadmap": roadmap["id"], "title": "RAG", "node_type": "section"},
        format="json",
    ).data
    client.post(f"{API}/competency", {"node": node["id"], "level": 2}, format="json")
    client.post(f"{API}/competency", {"node": node["id"], "level": 3}, format="json")
    data = client.get(f"{API}/insights/lifetime").data["competency"]
    assert data["roadmaps"][0]["by_level"] == [0, 0, 0, 1, 0]
    assert data["history"][-1]["competent_or_better"] == 1


def test_direction_blockers_stalled_and_waiting(client, user):
    a = client.post(f"{API}/goals", {"title": "Launch"}, format="json").data
    b = client.post(f"{API}/goals", {"title": "Raise money"}, format="json").data
    client.post(
        f"{API}/goals/{b['id']}/dependencies", {"depends_on": a["id"]}, format="json"
    )
    Goal.objects.filter(pk=a["id"]).update(
        created_at=timezone.now() - timedelta(days=60)
    )
    blocked = client.post(
        f"{API}/tasks", {"title": "Waiting on visa", "status": "blocked"}, format="json"
    ).data
    first = client.post(f"{API}/tasks", {"title": "Design"}, format="json").data
    second = client.post(f"{API}/tasks", {"title": "Build"}, format="json").data
    client.post(
        f"{API}/tasks/{second['id']}/dependencies",
        {"blocked_by": first["id"]},
        format="json",
    )
    client.post(
        f"{API}/reviews",
        {
            "kind": "goal",
            "goal": a["id"],
            "assessment": "off_track",
            "answers": {"challenged": "Time"},
        },
        format="json",
    )
    data = client.get(f"{API}/insights/direction").data
    goals = {row["title"]: row for row in data["goals"]}
    assert goals["Raise money"]["waiting_on"] == ["Launch"]
    assert goals["Launch"]["last_assessment"] == "off_track"
    assert data["blockers"]["blocked_tasks"][0]["title"] == "Waiting on visa"
    assert data["blockers"]["waiting_tasks"][0] == {
        "id": second["id"],
        "title": "Build",
        "waits_for": "Design",
    }
    assert data["blockers"]["goals_off_track"][0]["title"] == "Launch"
    assert data["blockers"]["difficulties"][0]["text"] == "Time"
    assert Task.objects.get(pk=blocked["id"]).status == "blocked"


def test_archived_work_is_not_counted_as_active(client):
    task = client.post(
        f"{API}/tasks",
        {"title": "Blocked then archived", "status": "blocked"},
        format="json",
    ).data
    client.post(f"{API}/tasks/{task['id']}/archive")
    data = client.get(f"{API}/insights/direction").data
    assert data["blockers"]["blocked_tasks"] == []
