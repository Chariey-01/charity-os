"""Goal horizons, priorities, review cadence, revision history, dependencies,
goal evidence and reviews; vision links, intention journal and movement."""

from datetime import date, timedelta

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from growth.models import ActivityEvent, Goal, GoalDependency

pytestmark = pytest.mark.django_db
API = "/api/v1"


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


def goal(client, **extra):
    response = client.post(
        f"{API}/goals", {"title": "Ship an AI product", **extra}, format="json"
    )
    assert response.status_code == 201, response.data
    return response.data


def test_goal_horizon_priority_and_validation(client):
    created = goal(client, horizon="long", priority=3)
    assert created["horizon"] == "long" and created["priority"] == 3
    assert goal(client, title="Default")["horizon"] == "short"
    bad = client.post(
        f"{API}/goals", {"title": "X", "horizon": "forever"}, format="json"
    )
    assert bad.status_code == 400
    bad = client.post(f"{API}/goals", {"title": "X", "priority": 9}, format="json")
    assert bad.status_code == 400


def test_review_cadence_sets_and_clears_next_review(client):
    created = goal(client, review_cadence="monthly")
    assert created["next_review_date"] is not None
    first = date.fromisoformat(created["next_review_date"])
    assert 27 <= (first - date.today()).days <= 32
    cleared = client.patch(
        f"{API}/goals/{created['id']}", {"review_cadence": "none"}, format="json"
    )
    assert cleared.data["next_review_date"] is None


def test_edits_are_kept_as_revision_history(client):
    created = goal(client, kind="measurable", target_value="10", metric_unit="clients")
    client.patch(
        f"{API}/goals/{created['id']}",
        {"title": "Ship two AI products", "target_value": "12"},
        format="json",
    )
    event = ActivityEvent.objects.get(subject_id=created["id"], kind="revised")
    changes = event.data["changes"]
    assert changes["title"] == {
        "from": "Ship an AI product",
        "to": "Ship two AI products",
    }
    assert changes["target_value"]["from"] == "10.00"
    history = client.get(f"{API}/goals/{created['id']}/overview").data["history"]
    assert any(row["kind"] == "revised" for row in history)


def test_dependencies_refuse_loops_and_other_users(client, other_client):
    a, b, c = goal(client, title="A"), goal(client, title="B"), goal(client, title="C")
    assert (
        client.post(
            f"{API}/goals/{a['id']}/dependencies",
            {"depends_on": b["id"]},
            format="json",
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"{API}/goals/{b['id']}/dependencies",
            {"depends_on": c["id"]},
            format="json",
        ).status_code
        == 201
    )
    loop = client.post(
        f"{API}/goals/{c['id']}/dependencies", {"depends_on": a["id"]}, format="json"
    )
    assert loop.status_code == 400 and "loop" in str(loop.data)
    itself = client.post(
        f"{API}/goals/{a['id']}/dependencies", {"depends_on": a["id"]}, format="json"
    )
    assert itself.status_code == 400
    theirs = goal(other_client, title="Theirs")
    refused = client.post(
        f"{API}/goals/{a['id']}/dependencies",
        {"depends_on": theirs["id"]},
        format="json",
    )
    assert refused.status_code == 400
    overview = client.get(f"{API}/goals/{a['id']}/overview").data
    assert [row["title"] for row in overview["depends_on"]] == ["B"]
    assert [
        row["title"]
        for row in client.get(f"{API}/goals/{b['id']}/overview").data["dependents"]
    ] == ["A"]
    removed = client.post(
        f"{API}/goals/{a['id']}/dependencies",
        {"depends_on": b["id"], "remove": True},
        format="json",
    )
    assert removed.status_code == 204
    assert GoalDependency.objects.count() == 1


def test_evidence_attaches_directly_to_goals_and_milestones(client, other_client):
    created = goal(client)
    milestone = client.post(
        f"{API}/milestones",
        {"goal": created["id"], "title": "First user"},
        format="json",
    ).data
    for parent, pid in (("goal", created["id"]), ("milestone", milestone["id"])):
        response = client.post(
            f"{API}/evidence",
            {"kind": "url", "url": "https://github.com/example/repo", parent: pid},
            format="json",
        )
        assert response.status_code == 201, response.data
    note = client.post(
        f"{API}/evidence",
        {"kind": "note", "text": "Demoed to 5 users", "goal": created["id"]},
        format="json",
    )
    assert note.status_code == 201
    two_parents = client.post(
        f"{API}/evidence",
        {
            "kind": "note",
            "text": "x",
            "goal": created["id"],
            "milestone": milestone["id"],
        },
        format="json",
    )
    assert two_parents.status_code in (400, 409)
    overview = client.get(f"{API}/goals/{created['id']}/overview").data
    assert len(overview["evidence"]) == 3
    assert other_client.get(f"{API}/evidence?goal={created['id']}").data == []
    theirs = other_client.post(
        f"{API}/evidence",
        {"kind": "note", "text": "x", "goal": created["id"]},
        format="json",
    )
    assert theirs.status_code == 400
    filtered = client.get(f"{API}/evidence?milestone={milestone['id']}").data
    assert len(filtered) == 1


def test_image_evidence_needs_an_uploaded_picture(client):
    from tests.test_attachments import png, upload

    created = goal(client)
    picture = upload(client, "proof.png", png()).data
    document = upload(client, "proof.pdf", b"%PDF-1.7").data
    ok = client.post(
        f"{API}/evidence",
        {"kind": "image", "attachment": picture["id"], "goal": created["id"]},
        format="json",
    )
    assert ok.status_code == 201, ok.data
    assert ok.data["attachment_url"].endswith("/content")
    wrong = client.post(
        f"{API}/evidence",
        {"kind": "image", "attachment": document["id"], "goal": created["id"]},
        format="json",
    )
    assert wrong.status_code == 400
    missing = client.post(
        f"{API}/evidence", {"kind": "file", "goal": created["id"]}, format="json"
    )
    assert missing.status_code == 400
    stray = client.post(
        f"{API}/evidence",
        {
            "kind": "note",
            "text": "x",
            "attachment": document["id"],
            "goal": created["id"],
        },
        format="json",
    )
    assert stray.status_code == 400
    assert (
        client.post(
            f"{API}/evidence",
            {"kind": "file", "attachment": document["id"], "goal": created["id"]},
            format="json",
        ).status_code
        == 201
    )


def test_goal_review_records_history_and_moves_next_review(client):
    created = goal(client, review_cadence="weekly")
    review = client.post(
        f"{API}/reviews",
        {
            "kind": "goal",
            "goal": created["id"],
            "answers": {"completed": "Prototype", "change_next": "Talk to users"},
            "assessment": "at_risk",
            "decision": "adjust",
        },
        format="json",
    )
    assert review.status_code == 201, review.data
    assert review.data["facts"]["progress"]["basis"] == "none"
    refreshed = Goal.objects.get(pk=created["id"])
    assert (
        refreshed.next_review_date == date.today() + timedelta(days=7)
        or refreshed.next_review_date > date.today()
    )
    overview = client.get(f"{API}/goals/{created['id']}/overview").data
    assert overview["reviews"][0]["assessment"] == "at_risk"
    assert any(row["kind"] == "reviewed" for row in overview["history"])


def test_vision_links_journal_and_movement(client, other_client):
    vision = client.post(
        f"{API}/vision",
        {
            "title": "Build tools that matter",
            "links": [{"label": "Inspiration", "url": "https://example.com/talk"}],
        },
        format="json",
    )
    assert vision.status_code == 201, vision.data
    vid = vision.data["id"]
    bad = client.patch(
        f"{API}/vision/{vid}",
        {"links": [{"url": "http://insecure.example"}]},
        format="json",
    )
    assert bad.status_code == 400
    created = goal(client, vision=vid)
    client.post(
        f"{API}/milestones", {"goal": created["id"], "title": "MVP"}, format="json"
    )
    entry = client.post(
        f"{API}/journal",
        {
            "kind": "intention",
            "title": "I build with care",
            "local_date": "2026-11-28",
            "vision": vid,
        },
        format="json",
    )
    assert entry.status_code == 201, entry.data
    overview = client.get(f"{API}/vision/{vid}/overview").data
    movement = overview["vision"]["movement"]
    assert movement["goals_total"] == 1 and movement["milestones_total"] == 1
    assert movement["journal_entries"] == 1
    assert overview["journal"][0]["title"] == "I build with care"
    assert (
        client.get(f"{API}/journal?vision={vid}").data[0]["vision_title"]
        == "Build tools that matter"
    )
    assert other_client.get(f"{API}/vision/{vid}/overview").status_code == 404
    theirs = other_client.post(
        f"{API}/journal",
        {"kind": "intention", "title": "x", "local_date": "2026-11-28", "vision": vid},
        format="json",
    )
    assert theirs.status_code == 400


def test_vision_image_src_prefers_upload(client):
    from tests.test_attachments import png, upload

    picture = upload(client, "home.png", png()).data
    vision = client.post(
        f"{API}/vision",
        {
            "title": "A home",
            "image": picture["id"],
            "image_url": "https://example.com/a.jpg",
        },
        format="json",
    ).data
    assert vision["image_src"] == f"/api/v1/attachments/{picture['id']}/content"
    linked = client.post(
        f"{API}/vision",
        {"title": "Garden", "image_url": "https://example.com/g.jpg"},
        format="json",
    ).data
    assert linked["image_src"] == "https://example.com/g.jpg"
