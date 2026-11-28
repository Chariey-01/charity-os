"""Weekly plans, period reviews, habits and routines, reading, challenge
pauses and check-ins, competency, learning notes, outline import and project
resources."""

from datetime import date, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APIClient

from challenges.models import Challenge
from growth.models import ActivityEvent
from habits import services as habit_services
from habits.models import Habit
from reflections.facts import period_range, previous_range, year_before
from reflections.models import PeriodReview
from roadmaps.models import RoadmapNode, RoadmapResource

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
def client(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


@pytest.fixture
def other_client():
    api = APIClient()
    api.force_authenticate(make_user("friend@example.com"))
    return api


def today():
    return timezone.localtime(timezone.now(), TZ).date()


# --- Weekly plan ------------------------------------------------------------------------


def test_weekly_plan_holds_at_most_five_outcomes(client, other_client):
    plan = client.get(f"{API}/weekly-plans/current").data
    assert date.fromisoformat(str(plan["week_start_date"])).isoweekday() == 1
    pid = plan["id"]
    client.patch(
        f"{API}/weekly-plans/{pid}",
        {"focus": "Ship the MVP", "capacity_hours": 30},
        format="json",
    )
    goal = client.post(f"{API}/goals", {"title": "Launch"}, format="json").data
    ids = []
    for index in range(5):
        response = client.post(
            f"{API}/weekly-plans/{pid}/outcomes",
            {"title": f"Outcome {index}", "goal": goal["id"] if index == 0 else None},
            format="json",
        )
        assert response.status_code == 201, response.data
        ids.append(response.data["id"])
    sixth = client.post(
        f"{API}/weekly-plans/{pid}/outcomes", {"title": "Too many"}, format="json"
    )
    assert sixth.status_code == 400
    done = client.post(
        f"{API}/weekly-outcomes/{ids[0]}/status", {"status": "done"}, format="json"
    )
    assert done.data["status"] == "done" and done.data["closed_at"]
    client.post(
        f"{API}/weekly-outcomes/{ids[1]}/status", {"status": "dropped"}, format="json"
    )
    assert (
        client.post(
            f"{API}/weekly-plans/{pid}/outcomes",
            {"title": "Replacement"},
            format="json",
        ).status_code
        == 201
    )
    current = client.get(f"{API}/weekly-plans/current").data
    assert current["focus"] == "Ship the MVP" and len(current["outcomes"]) == 6
    assert current["outcomes"][0]["goal_title"] == "Launch"
    assert (
        other_client.post(
            f"{API}/weekly-outcomes/{ids[2]}/status", {"status": "done"}, format="json"
        ).status_code
        == 400
    )
    assert other_client.get(f"{API}/weekly-plans/{pid}").status_code == 404
    assert client.delete(f"{API}/weekly-plans/{pid}").status_code == 405


# --- Period reviews -----------------------------------------------------------------------


def test_period_helpers():
    assert period_range("month", date(2026, 2, 10)) == (
        date(2026, 2, 1),
        date(2026, 2, 28),
    )
    assert period_range("quarter", date(2026, 5, 3)) == (
        date(2026, 4, 1),
        date(2026, 6, 30),
    )
    assert period_range("half_year", date(2026, 9, 1)) == (
        date(2026, 7, 1),
        date(2026, 12, 31),
    )
    assert period_range("year", date(2026, 9, 1)) == (
        date(2026, 1, 1),
        date(2026, 12, 31),
    )
    assert previous_range(date(2026, 3, 1), date(2026, 3, 31)) == (
        date(2026, 1, 29),
        date(2026, 2, 28),
    )
    assert year_before(date(2028, 2, 29), date(2028, 3, 1)) == (
        date(2027, 2, 28),
        date(2027, 3, 1),
    )


def test_monthly_review_snapshots_facts_and_keeps_revisions(client):
    task = client.post(f"{API}/tasks", {"title": "Finish chapter"}, format="json").data
    client.post(f"{API}/tasks/{task['id']}/complete")
    prepared = client.get(f"{API}/reviews/prepare?kind=month").data
    assert prepared["facts"]["execution"]["tasks_completed"] == 1
    assert [q["key"] for q in prepared["questions"]][0] == "planned"
    created = client.post(
        f"{API}/reviews",
        {
            "kind": "month",
            "answers": {"learned": "Consistency beats intensity"},
            "rating": 4,
        },
        format="json",
    )
    assert created.status_code == 201, created.data
    assert created.data["facts"]["execution"]["tasks_completed_titles"] == [
        "Finish chapter"
    ]
    assert created.data["title"].startswith("Monthly review")
    rid = created.data["id"]
    again = client.post(f"{API}/reviews", {"kind": "month"}, format="json")
    assert again.status_code == 409 and again.data["existing"] == rid
    bad = client.patch(
        f"{API}/reviews/{rid}", {"answers": {"mood": "x"}}, format="json"
    )
    assert bad.status_code == 400
    revised = client.patch(
        f"{API}/reviews/{rid}",
        {"answers": {"learned": "Rest matters too"}},
        format="json",
    )
    assert revised.data["version"] == 2
    assert revised.data["revisions"][0]["answers"] == {
        "learned": "Consistency beats intensity"
    }
    # Facts are a snapshot: completing another task does not change them...
    other = client.post(f"{API}/tasks", {"title": "Second"}, format="json").data
    client.post(f"{API}/tasks/{other['id']}/complete")
    assert (
        client.get(f"{API}/reviews/{rid}").data["facts"]["execution"]["tasks_completed"]
        == 1
    )
    # ...until they are recounted on purpose, and the old ones are kept.
    refreshed = client.post(f"{API}/reviews/{rid}/refresh-facts").data
    assert refreshed["facts"]["execution"]["tasks_completed"] == 2
    assert refreshed["revisions"][-1]["facts"]["execution"]["tasks_completed"] == 1
    assert client.delete(f"{API}/reviews/{rid}").status_code == 405
    assert (
        ActivityEvent.objects.filter(subject_type="review", kind="created").count() == 1
    )


def test_all_period_kinds_and_isolation(client, other_client):
    for kind in ("quarter", "half_year", "year"):
        assert (
            client.post(f"{API}/reviews", {"kind": kind}, format="json").status_code
            == 201
        )
    assert other_client.get(f"{API}/reviews").data == []
    rid = PeriodReview.objects.first().pk
    assert other_client.get(f"{API}/reviews/{rid}").status_code == 404
    assert (
        other_client.patch(
            f"{API}/reviews/{rid}", {"rating": 1}, format="json"
        ).status_code
        == 404
    )
    assert (
        client.post(f"{API}/reviews", {"kind": "decade"}, format="json").status_code
        == 400
    )
    goal = client.post(f"{API}/goals", {"title": "G"}, format="json").data
    assert (
        other_client.post(
            f"{API}/reviews", {"kind": "goal", "goal": goal["id"]}, format="json"
        ).status_code
        == 400
    )


def test_due_reviews_suggest_periods_and_goals(client, user):
    user.date_joined = timezone.now() - timedelta(days=400)
    user.save()
    client.post(
        f"{API}/goals",
        {"title": "Review me", "review_cadence": "weekly"},
        format="json",
    )
    from growth.models import Goal

    Goal.objects.update(next_review_date=today() - timedelta(days=1))
    due = client.get(f"{API}/reviews/due").data
    assert {row["kind"] for row in due["periods"]} == {
        "month",
        "quarter",
        "half_year",
        "year",
    }
    assert due["goals"][0]["title"] == "Review me"


def test_project_and_challenge_reviews(client):
    project = client.post(f"{API}/projects", {"name": "QUAHAXTON"}, format="json").data
    review = client.post(
        f"{API}/reviews",
        {"kind": "project", "project": project["id"], "assessment": "on_track"},
        format="json",
    )
    assert review.status_code == 201, review.data
    assert "tasks_open" in review.data["facts"]
    overview = client.get(f"{API}/projects/{project['id']}/overview").data
    assert overview["reviews"][0]["assessment"] == "on_track"
    challenge = client.post(
        f"{API}/challenges",
        {
            "name": "30 days of code",
            "start_date": str(today() - timedelta(days=3)),
            "end_date": str(today() + timedelta(days=26)),
            "status": "active",
        },
        format="json",
    ).data
    review = client.post(
        f"{API}/reviews",
        {"kind": "challenge", "challenge": challenge["id"]},
        format="json",
    )
    assert review.status_code == 201
    assert review.data["facts"]["days_elapsed"] == 4


# --- Habits -------------------------------------------------------------------------------


def test_habit_validation(client):
    assert (
        client.post(
            f"{API}/habits", {"name": "Run", "cadence": "weekdays"}, format="json"
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{API}/habits", {"name": "Run", "cadence": "weekly"}, format="json"
        ).status_code
        == 400
    )
    assert (
        client.post(
            f"{API}/habits", {"name": "Water", "measure": "count"}, format="json"
        ).status_code
        == 400
    )
    ok = client.post(
        f"{API}/habits",
        {"name": "Run", "cadence": "weekdays", "weekdays": [5, 1, 1, 3]},
        format="json",
    )
    assert ok.status_code == 201 and ok.data["weekdays"] == [1, 3, 5]
    assert ok.data["start_date"] == str(today()) or str(ok.data["start_date"]) == str(
        today()
    )
    dup = client.post(f"{API}/habits", {"name": "run"}, format="json")
    assert dup.status_code in (400, 409)


def test_habit_logging_consistency_and_today(client, user):
    routine = client.post(
        f"{API}/routines", {"name": "Morning", "time_of_day": "morning"}, format="json"
    ).data
    habit = client.post(
        f"{API}/habits",
        {
            "name": "Read 20 pages",
            "measure": "count",
            "target_value": "20",
            "unit": "pages",
            "routine": routine["id"],
            "start_date": str(today() - timedelta(days=9)),
        },
        format="json",
    ).data
    for offset, value in ((0, 25), (1, 10), (2, 20)):
        day = today() - timedelta(days=offset)
        logged = client.post(
            f"{API}/habits/{habit['id']}/log",
            {"local_date": str(day), "value": value},
            format="json",
        )
        assert logged.status_code == 200, logged.data
    future = client.post(
        f"{API}/habits/{habit['id']}/log",
        {"local_date": str(today() + timedelta(days=1))},
        format="json",
    )
    assert future.status_code == 400
    before_start = client.post(
        f"{API}/habits/{habit['id']}/log",
        {"local_date": str(today() - timedelta(days=30))},
        format="json",
    )
    assert before_start.status_code == 400
    board = client.get(f"{API}/habits/today").data
    row = board["habits"][0]
    assert row["done"] is True and row["due_today"] is True
    assert row["consistency_30d"] == {"due": 10, "done": 2, "percent": 20}
    assert board["routines"][0]["name"] == "Morning"
    # Logging again replaces the day's value (0 records "not done").
    client.post(
        f"{API}/habits/{habit['id']}/log",
        {"local_date": str(today()), "value": 0},
        format="json",
    )
    assert client.get(f"{API}/habits/today").data["habits"][0]["done"] is False
    history = client.get(f"{API}/habits/{habit['id']}/history").data
    assert history["logs"][0]["value"] == "0.00"


def test_paused_days_are_never_counted_as_missed(user):
    habit = Habit.objects.create(
        user=user, name="Meditate", start_date=date(2026, 1, 1)
    )
    logs = {date(2026, 1, 1): 1, date(2026, 1, 2): 1}
    habit.pauses = [{"from": "2026-01-03", "to": "2026-01-07"}]
    result = habit_services.consistency(
        habit, logs, date(2026, 1, 1), date(2026, 1, 10), today=date(2026, 1, 10)
    )
    assert result == {"due": 5, "done": 2, "percent": 40}


def test_weekly_target_and_streaks(user):
    habit = Habit.objects.create(
        user=user,
        name="Gym",
        cadence="weekly",
        times_per_week=3,
        start_date=date(2026, 1, 5),
    )
    logs = {
        date(2026, 1, 5): 1,
        date(2026, 1, 7): 1,
        date(2026, 1, 9): 1,
        date(2026, 1, 12): 1,
    }
    result = habit_services.consistency(
        habit, logs, date(2026, 1, 5), date(2026, 1, 18), today=date(2026, 1, 18)
    )
    assert result == {"due": 6, "done": 4, "percent": 67}
    daily = Habit.objects.create(user=user, name="Walk", start_date=date(2026, 1, 1))
    walk = {date(2026, 1, d): 1 for d in (1, 2, 4, 5, 6)}
    assert habit_services.current_streak(daily, walk, today=date(2026, 1, 6)) == 3
    assert (
        habit_services.current_streak(daily, walk, today=date(2026, 1, 7)) == 3
    )  # today not logged yet


def test_habit_pause_resume_api(client):
    habit = client.post(f"{API}/habits", {"name": "Stretch"}, format="json").data
    paused = client.post(f"{API}/habits/{habit['id']}/pause").data
    assert paused["status"] == "paused" and paused["pauses"][0]["to"] is None
    resumed = client.post(f"{API}/habits/{habit['id']}/resume").data
    assert resumed["status"] == "active"


# --- Reading -------------------------------------------------------------------------------


def test_reading_progress_and_finish(client):
    book = client.post(
        f"{API}/reading",
        {"title": "Designing ML Systems", "author": "Chip Huyen", "total_pages": 300},
        format="json",
    ).data
    assert book["status"] == "want"
    logged = client.post(
        f"{API}/reading/{book['id']}/logs",
        {"to_page": 40, "minutes": 50},
        format="json",
    )
    assert logged.status_code == 201, logged.data
    assert (
        logged.data["item"]["status"] == "reading"
        and logged.data["item"]["current_page"] == 40
    )
    assert logged.data["logs"][0]["pages"] == 40
    too_far = client.post(
        f"{API}/reading/{book['id']}/logs", {"to_page": 400}, format="json"
    )
    assert too_far.status_code == 400
    empty = client.post(f"{API}/reading/{book['id']}/logs", {}, format="json")
    assert empty.status_code == 400
    finished = client.post(
        f"{API}/reading/{book['id']}/status",
        {"status": "finished", "rating": 5},
        format="json",
    )
    assert (
        finished.data["status"] == "finished" and finished.data["current_page"] == 300
    )
    assert (
        ActivityEvent.objects.filter(subject_type="reading", kind="completed").count()
        == 1
    )
    facts = client.get(f"{API}/reviews/prepare?kind=month").data["facts"]
    assert facts["wellbeing"]["reading_pages"] == 40
    assert facts["wellbeing"]["books_finished"] == ["Designing ML Systems"]


# --- Challenges ----------------------------------------------------------------------------


def make_challenge(client, days_ago=5, length=96):
    start = today() - timedelta(days=days_ago)
    response = client.post(
        f"{API}/challenges",
        {
            "name": "Road to 2027",
            "start_date": str(start),
            "end_date": str(start + timedelta(days=length - 1)),
            "status": "active",
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    return response.data


def test_pause_and_resume_extends_the_end_date(client):
    challenge = make_challenge(client)
    end = date.fromisoformat(str(challenge["end_date"]))
    paused = client.post(
        f"{API}/challenges/{challenge['id']}/pause", {"reason": "Exams"}, format="json"
    )
    assert paused.data["status"] == "paused"
    assert (
        client.post(f"{API}/challenges/{challenge['id']}/pause").data["status"]
        == "paused"
    )
    from challenges.models import ChallengePause

    ChallengePause.objects.update(paused_on=today() - timedelta(days=3))
    resumed = client.post(
        f"{API}/challenges/{challenge['id']}/resume", {"extend": True}, format="json"
    )
    assert resumed.data["status"] == "active"
    assert date.fromisoformat(str(resumed.data["end_date"])) == end + timedelta(days=3)
    overview = client.get(f"{API}/challenges/{challenge['id']}/overview").data
    assert overview["pauses"][0]["extended_days"] == 3
    assert {row["kind"] for row in overview["history"]} >= {"paused", "resumed"}


def test_resume_without_extension_and_patch_path(client):
    challenge = make_challenge(client)
    end = challenge["end_date"]
    client.patch(
        f"{API}/challenges/{challenge['id']}", {"status": "paused"}, format="json"
    )
    assert Challenge.objects.get(pk=challenge["id"]).pauses.count() == 1
    resumed = client.post(
        f"{API}/challenges/{challenge['id']}/resume", {"extend": False}, format="json"
    )
    assert str(resumed.data["end_date"]) == str(end)


def test_challenge_checkins_and_milestones(client, other_client):
    challenge = make_challenge(client)
    cid = challenge["id"]
    assert (
        client.post(
            f"{API}/challenges/{cid}/checkins", {"note": "Coded 2h"}, format="json"
        ).status_code
        == 201
    )
    missed = client.post(
        f"{API}/challenges/{cid}/checkins",
        {"local_date": str(today() - timedelta(days=1)), "done": False},
        format="json",
    )
    assert missed.status_code == 201
    before = client.post(
        f"{API}/challenges/{cid}/checkins",
        {"local_date": str(today() - timedelta(days=30))},
        format="json",
    )
    assert before.status_code == 400
    future = client.post(
        f"{API}/challenges/{cid}/checkins",
        {"local_date": str(today() + timedelta(days=1))},
        format="json",
    )
    assert future.status_code == 400
    milestone = client.post(
        f"{API}/milestones", {"challenge": cid, "title": "Day 30"}, format="json"
    )
    assert milestone.status_code == 201, milestone.data
    two = client.post(
        f"{API}/milestones",
        {
            "challenge": cid,
            "goal": client.post(f"{API}/goals", {"title": "G"}, format="json").data[
                "id"
            ],
            "title": "x",
        },
        format="json",
    )
    assert two.status_code == 400
    overview = client.get(f"{API}/challenges/{cid}/overview").data
    assert overview["facts"]["checked_in"] == 1 and overview["facts"]["missed"] == 1
    assert overview["milestones"][0]["title"] == "Day 30"
    assert other_client.get(f"{API}/challenges/{cid}/overview").status_code == 404
    assert (
        other_client.post(
            f"{API}/challenges/{cid}/checkins", {}, format="json"
        ).status_code
        == 404
    )


# --- Competency, notes, outline, project workspace ----------------------------------------


def roadmap_with_stage(client):
    roadmap = client.post(
        f"{API}/roadmaps", {"title": "AI Engineering"}, format="json"
    ).data
    stage = client.post(
        f"{API}/roadmap-nodes",
        {"roadmap": roadmap["id"], "title": "Transformers", "node_type": "section"},
        format="json",
    ).data
    return roadmap, stage


def test_competency_is_append_only_history(client, other_client):
    roadmap, stage = roadmap_with_stage(client)
    for level in (1, 3):
        response = client.post(
            f"{API}/competency",
            {
                "node": stage["id"],
                "level": level,
                "method": "project",
                "note": "Built a mini GPT",
            },
            format="json",
        )
        assert response.status_code == 201, response.data
    assert (
        client.post(
            f"{API}/competency", {"node": stage["id"], "level": 7}, format="json"
        ).status_code
        == 400
    )
    summary = client.get(f"{API}/roadmaps/{roadmap['id']}/competency").data
    assert summary["by_level"] == [0, 0, 0, 1, 0]
    history = client.get(f"{API}/competency?node={stage['id']}").data
    assert [row["level"] for row in history] == [3, 1]
    assert (
        client.patch(
            f"{API}/competency/{history[0]['id']}", {"level": 4}, format="json"
        ).status_code
        == 405
    )
    assert client.delete(f"{API}/competency/{history[0]['id']}").status_code == 405
    event = (
        ActivityEvent.objects.filter(kind="assessed").order_by("-occurred_at").first()
    )
    assert event.data["level"] == 3 and event.data["previous"] == 1
    assert (
        other_client.post(
            f"{API}/competency", {"node": stage["id"], "level": 2}, format="json"
        ).status_code
        == 400
    )


def test_learning_notes_keep_revisions(client):
    _, stage = roadmap_with_stage(client)
    note = client.post(
        f"{API}/learning-notes",
        {"node": stage["id"], "body": "Attention is a weighted sum", "kind": "insight"},
        format="json",
    )
    assert note.status_code == 201, note.data
    edited = client.patch(
        f"{API}/learning-notes/{note.data['id']}",
        {"body": "Attention: softmax(QK^T)V"},
        format="json",
    )
    assert edited.data["revisions"][0]["body"] == "Attention is a weighted sum"


def test_outline_import(client):
    roadmap, _ = roadmap_with_stage(client)
    outline = """# Game development
- Engines
  - Godot basics
  https://docs.godotengine.org/
  - Physics
# Shipping
- Itch.io release
"""
    preview = client.post(
        f"{API}/roadmaps/{roadmap['id']}/import-outline",
        {"outline": outline, "preview": True},
        format="json",
    )
    assert preview.status_code == 200
    assert [n["title"] for n in preview.data["tree"]] == [
        "Game development",
        "Shipping",
    ]
    assert RoadmapNode.objects.filter(roadmap_id=roadmap["id"]).count() == 1
    created = client.post(
        f"{API}/roadmaps/{roadmap['id']}/import-outline",
        {"outline": outline},
        format="json",
    )
    assert created.status_code == 201 and created.data["created"] == 6
    godot = RoadmapNode.objects.get(title="Godot basics")
    assert godot.node_type == "item" and godot.parent.title == "Engines"
    assert (
        RoadmapResource.objects.get(node=godot).url == "https://docs.godotengine.org/"
    )
    assert (
        client.post(
            f"{API}/roadmaps/{roadmap['id']}/import-outline",
            {"outline": "   "},
            format="json",
        ).status_code
        == 400
    )


def test_project_roadmap_link_and_resources(client, other_client):
    roadmap, stage = roadmap_with_stage(client)
    project = client.post(
        f"{API}/projects",
        {
            "name": "Mini GPT",
            "roadmap_node": stage["id"],
            "objectives": "Train a char model\nWrite it up",
        },
        format="json",
    )
    assert project.status_code == 201, project.data
    assert str(project.data["roadmap"]) == roadmap["id"]
    assert project.data["roadmap_node_title"] == "Transformers"
    other_roadmap = client.post(
        f"{API}/roadmaps", {"title": "Other"}, format="json"
    ).data
    mismatch = client.patch(
        f"{API}/projects/{project.data['id']}",
        {"roadmap": other_roadmap["id"]},
        format="json",
    )
    assert mismatch.status_code == 400
    link = client.post(
        f"{API}/project-resources",
        {
            "project": project.data["id"],
            "label": "Repo",
            "kind": "repo",
            "url": "https://github.com/me/minigpt",
        },
        format="json",
    )
    assert link.status_code == 201, link.data
    from tests.test_attachments import upload

    document = upload(client, "spec.pdf", b"%PDF-1.7").data
    file_resource = client.post(
        f"{API}/project-resources",
        {
            "project": project.data["id"],
            "label": "Spec",
            "kind": "doc",
            "attachment": document["id"],
        },
        format="json",
    )
    assert file_resource.status_code == 201, file_resource.data
    assert file_resource.data["attachment_name"] == "spec.pdf"
    neither = client.post(
        f"{API}/project-resources",
        {"project": project.data["id"], "label": "x"},
        format="json",
    )
    assert neither.status_code == 400
    both = client.post(
        f"{API}/project-resources",
        {
            "project": project.data["id"],
            "label": "x",
            "url": "https://a.example",
            "attachment": document["id"],
        },
        format="json",
    )
    assert both.status_code == 400
    overview = client.get(f"{API}/projects/{project.data['id']}/overview").data
    assert [r["label"] for r in overview["resources"]] == ["Repo", "Spec"]
    assert "focus_minutes" in overview["time"]
    theirs = other_client.post(
        f"{API}/project-resources",
        {"project": project.data["id"], "label": "x", "url": "https://a.example"},
        format="json",
    )
    assert theirs.status_code == 400


def test_every_new_list_endpoint_answers(client):
    """List views use a list serializer; none may assume a single one."""
    roadmap, stage = roadmap_with_stage(client)
    client.post(f"{API}/habits", {"name": "Walk"}, format="json")
    client.post(f"{API}/routines", {"name": "Morning"}, format="json")
    client.post(f"{API}/reading", {"title": "A book"}, format="json")
    client.post(
        f"{API}/learning-notes", {"node": stage["id"], "body": "x"}, format="json"
    )
    client.post(f"{API}/competency", {"node": stage["id"], "level": 1}, format="json")
    client.post(f"{API}/reviews", {"kind": "month"}, format="json")
    client.get(f"{API}/weekly-plans/current")
    for path in (
        "habits",
        "routines",
        "reading",
        f"learning-notes?node={stage['id']}",
        "learning-notes",
        "competency",
        "reviews",
        "weekly-plans",
        "project-resources",
        "attachments",
        "milestones",
        "journal",
        "evidence",
    ):
        response = client.get(f"{API}/{path}")
        assert response.status_code == 200, (path, response.status_code)
        assert isinstance(response.data, list), path
    assert len(client.get(f"{API}/habits").data) == 1
    assert len(client.get(f"{API}/learning-notes").data) == 1
