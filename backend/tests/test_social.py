"""Group challenges, sharing, kudos, comments, feed and notifications, with
two- and three-account privacy checks."""

from datetime import timedelta
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.utils import timezone
from rest_framework.test import APIClient

from community.models import (
    Comment,
    GroupMember,
    Kudos,
    Notification,
    Partnership,
    Post,
)

pytestmark = pytest.mark.django_db(transaction=False)
API = "/api/v1"
TZ = ZoneInfo("Africa/Nairobi")


def make_user(email, name):
    return get_user_model().objects.create_user(
        email, "password", timezone="Africa/Nairobi", display_name=name
    )


def as_client(user):
    api = APIClient()
    api.force_authenticate(user)
    return api


@pytest.fixture
def amina():
    return make_user("amina@example.com", "Amina")


@pytest.fixture
def ben():
    return make_user("ben@example.com", "Ben")


@pytest.fixture
def chloe():
    return make_user("chloe@example.com", "Chloe")


def today():
    return timezone.localtime(timezone.now(), TZ).date()


def partner(owner, partner_user, **flags):
    return Partnership.objects.create(
        owner=owner,
        partner=partner_user,
        invited_email=partner_user.email,
        status="active",
        accepted_at=timezone.now(),
        **flags,
    )


def make_group(client, **extra):
    response = client.post(
        f"{API}/groups",
        {
            "name": "30 days of Python",
            "start_date": str(today() - timedelta(days=2)),
            "end_date": str(today() + timedelta(days=27)),
            **extra,
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    return response.data


# --- Groups ----------------------------------------------------------------------------


def test_group_invitation_join_and_checkins(amina, ben, chloe):
    a, b, c = as_client(amina), as_client(ben), as_client(chloe)
    group = make_group(a)
    gid = group["id"]
    assert group["role"] == "organiser"
    assert (
        a.post(
            f"{API}/groups/{gid}/invite", {"email": "ben@example.com"}, format="json"
        ).status_code
        == 201
    )
    assert Notification.objects.filter(user=ben, kind="group_invite").exists()
    # Invited but not joined: sees only enough to decide.
    preview = b.get(f"{API}/groups/{gid}").data
    assert preview["membership"] == "invited" and "members" not in preview
    # Strangers get 404, not a hint that the group exists.
    assert c.get(f"{API}/groups/{gid}").status_code == 404
    assert c.post(f"{API}/groups/{gid}/checkin", {}, format="json").status_code == 404
    assert (
        b.post(f"{API}/groups/{gid}/respond", {"accept": True}, format="json").data[
            "membership"
        ]
        == "active"
    )
    assert Notification.objects.filter(user=amina, kind="group_joined").exists()
    # Only the organiser invites.
    assert (
        b.post(
            f"{API}/groups/{gid}/invite", {"email": "chloe@example.com"}, format="json"
        ).status_code
        == 403
    )
    checked = b.post(
        f"{API}/groups/{gid}/checkin", {"note": "Finished chapter 2"}, format="json"
    )
    assert checked.status_code == 201, checked.data
    assert checked.data["checked_in_today"] is True
    again = b.post(
        f"{API}/groups/{gid}/checkin", {"note": "Edited note"}, format="json"
    )
    assert again.status_code == 201
    overview = a.get(f"{API}/groups/{gid}").data
    members = {row["name"]: row for row in overview["members"]}
    assert members["Ben"]["checkins"] == 1 and members["Amina"]["checkins"] == 0
    assert [row["name"] for row in overview["members"]] == [
        "Amina",
        "Ben",
    ]  # by name, not rank
    assert overview["feed"][0]["title"].startswith("Day 3")
    assert overview["feed"][0]["body"] == "Finished chapter 2"
    future = b.post(
        f"{API}/groups/{gid}/checkin",
        {"local_date": str(today() + timedelta(days=1))},
        format="json",
    )
    assert future.status_code == 400


def test_join_link_and_regeneration(amina, ben, chloe):
    a, b, c = as_client(amina), as_client(ben), as_client(chloe)
    gid = make_group(a)["id"]
    path = a.post(f"{API}/groups/{gid}/join-link", {}, format="json").data["path"]
    code = path.split("code=")[1]
    assert (
        b.post(f"{API}/groups/join", {"code": code}, format="json").status_code == 200
    )
    a.post(
        f"{API}/groups/{gid}/join-link", {}, format="json"
    )  # new code: the old one stops working
    assert (
        c.post(f"{API}/groups/join", {"code": code}, format="json").status_code == 400
    )
    assert c.post(f"{API}/groups/join", {"code": ""}, format="json").status_code == 400
    a.post(f"{API}/groups/{gid}/join-link", {"enabled": False}, format="json")
    assert a.get(f"{API}/groups/{gid}").data["join_link_enabled"] is False


def test_email_invite_before_account_is_claimed(amina):
    a = as_client(amina)
    gid = make_group(a)["id"]
    a.post(
        f"{API}/groups/{gid}/invite", {"email": "newcomer@example.com"}, format="json"
    )
    newcomer = make_user("newcomer@example.com", "Nia")
    rows = as_client(newcomer).get(f"{API}/groups").data
    assert rows[0]["membership"] == "invited" and rows[0]["invited_by"] == "Amina"


def test_organiser_leaving_hands_over(amina, ben):
    a, b = as_client(amina), as_client(ben)
    gid = make_group(a)["id"]
    code = (
        a.post(f"{API}/groups/{gid}/join-link", {}, format="json")
        .data["path"]
        .split("code=")[1]
    )
    b.post(f"{API}/groups/join", {"code": code}, format="json")
    assert a.post(f"{API}/groups/{gid}/leave").data["membership"] == "left"
    assert GroupMember.objects.get(group_id=gid, user=ben).role == "organiser"
    assert a.get(f"{API}/groups/{gid}").data.get("members") is None


# --- Sharing and privacy ------------------------------------------------------------------


def test_partner_posts_are_visible_only_to_active_unpaused_partners(amina, ben, chloe):
    a, b, c = as_client(amina), as_client(ben), as_client(chloe)
    no_partner = a.post(
        f"{API}/posts", {"audience": "partners", "title": "Hi"}, format="json"
    )
    assert no_partner.status_code == 400
    link = partner(amina, ben)
    goal = a.post(
        f"{API}/goals", {"title": "Run a 10K", "why": "private reason"}, format="json"
    ).data
    post = a.post(
        f"{API}/posts",
        {
            "audience": "partners",
            "subject_type": "goal",
            "subject_id": goal["id"],
            "body": "Halfway!",
        },
        format="json",
    )
    assert post.status_code == 201, post.data
    pid = post.data["id"]
    assert post.data["title"] == "Run a 10K"
    assert "why" not in post.data["snapshot"] and "private reason" not in str(post.data)
    assert Notification.objects.filter(user=ben, kind="post").exists()
    assert [p["id"] for p in b.get(f"{API}/feed").data["posts"]] == [pid]
    assert c.get(f"{API}/feed").data["posts"] == []
    assert c.get(f"{API}/posts/{pid}").status_code == 404
    assert c.post(f"{API}/posts/{pid}/kudos", {}, format="json").status_code == 404
    assert (
        c.post(f"{API}/posts/{pid}/comments", {"body": "hi"}, format="json").status_code
        == 404
    )
    # The snapshot never follows later private edits.
    a.patch(f"{API}/goals/{goal['id']}", {"title": "Run a marathon"}, format="json")
    assert b.get(f"{API}/posts/{pid}").data["title"] == "Run a 10K"
    # Pausing or ending sharing hides it again.
    link.paused = True
    link.save()
    assert b.get(f"{API}/posts/{pid}").status_code == 404
    link.paused = False
    link.status = "ended"
    link.save()
    assert b.get(f"{API}/feed").data["posts"] == []
    # Partners can never touch the owner's records.
    assert (
        b.patch(
            f"{API}/goals/{goal['id']}", {"title": "hacked"}, format="json"
        ).status_code
        == 404
    )
    # Sharing is one-way: Ben's posts are not visible to Amina without his partnership.
    partner(amina, ben)
    assert (
        b.post(
            f"{API}/posts", {"audience": "partners", "title": "x"}, format="json"
        ).status_code
        == 400
    )


def test_cannot_share_someone_elses_record(amina, ben):
    a, b = as_client(amina), as_client(ben)
    partner(ben, amina)
    goal = a.post(f"{API}/goals", {"title": "Mine"}, format="json").data
    refused = b.post(
        f"{API}/posts",
        {"audience": "partners", "subject_type": "goal", "subject_id": goal["id"]},
        format="json",
    )
    assert refused.status_code == 400


def test_kudos_and_comments_with_notifications(amina, ben):
    a, b = as_client(amina), as_client(ben)
    partner(amina, ben)
    pid = a.post(
        f"{API}/posts",
        {"audience": "partners", "title": "Finished the course"},
        format="json",
    ).data["id"]
    assert (
        a.post(f"{API}/posts/{pid}/kudos", {}, format="json").status_code == 400
    )  # not on your own
    given = b.post(f"{API}/posts/{pid}/kudos", {}, format="json").data
    assert given["kudos"] == 1 and given["gave_kudos"] is True
    b.post(f"{API}/posts/{pid}/kudos", {}, format="json")
    assert Kudos.objects.count() == 1
    assert Notification.objects.filter(user=amina, kind="kudos").count() == 1
    commented = b.post(
        f"{API}/posts/{pid}/comments", {"body": "So proud of you"}, format="json"
    )
    assert commented.status_code == 201 and commented.data["comments_total"] == 1
    assert Notification.objects.filter(user=amina, kind="comment").exists()
    assert (
        b.post(
            f"{API}/posts/{pid}/comments", {"body": "   "}, format="json"
        ).status_code
        == 400
    )
    assert (
        b.post(
            f"{API}/posts/{pid}/comments", {"body": "x" * 1001}, format="json"
        ).status_code
        == 400
    )
    a.post(f"{API}/posts/{pid}/comments", {"body": "Thank you!"}, format="json")
    assert Notification.objects.filter(user=ben, kind="comment").exists()
    # The post's author may hide any comment on it; others only their own.
    theirs = Comment.objects.get(body="So proud of you")
    mine = Comment.objects.get(body="Thank you!")
    assert b.post(f"{API}/comments/{mine.pk}/hide").status_code == 403
    assert a.post(f"{API}/comments/{theirs.pk}/hide").status_code == 200
    assert b.get(f"{API}/posts/{pid}").data["comments_total"] == 1
    # Only the author archives a post.
    assert b.post(f"{API}/posts/{pid}/archive").status_code == 403
    assert a.post(f"{API}/posts/{pid}/archive").data["archived"] is True
    assert b.get(f"{API}/posts/{pid}").status_code == 404


def test_group_posts_reach_members_only(amina, ben, chloe):
    a, b, c = as_client(amina), as_client(ben), as_client(chloe)
    gid = make_group(a)["id"]
    code = (
        a.post(f"{API}/groups/{gid}/join-link", {}, format="json")
        .data["path"]
        .split("code=")[1]
    )
    b.post(f"{API}/groups/join", {"code": code}, format="json")
    refused = c.post(
        f"{API}/posts", {"audience": "group", "group": gid, "title": "x"}, format="json"
    )
    assert refused.status_code == 404
    post = a.post(
        f"{API}/posts",
        {"audience": "group", "group": gid, "title": "Week one done"},
        format="json",
    )
    assert post.status_code == 201
    assert b.get(f"{API}/feed").data["posts"][0]["group"]["id"] == gid
    assert c.get(f"{API}/feed").data["posts"] == []
    b.post(f"{API}/groups/{gid}/leave")
    assert b.get(f"{API}/feed").data["posts"] == []


def test_notifications_inbox_and_preferences(amina, ben):
    a, b = as_client(amina), as_client(ben)
    partner(amina, ben)
    pid = a.post(
        f"{API}/posts", {"audience": "partners", "title": "Update"}, format="json"
    ).data["id"]
    with (
        mock.patch("notifications.services.deliver") as deliver,
        mock.patch("django.db.transaction.on_commit", side_effect=lambda fn: fn()),
    ):
        b.post(f"{API}/posts/{pid}/kudos", {}, format="json")
        assert deliver.call_count == 1
        prefs = amina.preferences if hasattr(amina, "preferences") else None
        from users.models import UserPreferences

        prefs, _ = UserPreferences.objects.get_or_create(user=amina)
        prefs.notify_social_push = False
        prefs.save()
        b.post(f"{API}/posts/{pid}/comments", {"body": "Nice"}, format="json")
        assert deliver.call_count == 1  # in-app only
    inbox = a.get(f"{API}/notifications").data
    assert inbox["unread"] == 2
    first = inbox["items"][0]["id"]
    assert (
        a.post(f"{API}/notifications/read", {"ids": [first]}, format="json").data[
            "marked"
        ]
        == 1
    )
    assert a.post(f"{API}/notifications/read", {}, format="json").data["marked"] == 1
    assert a.get(f"{API}/notifications/unread").data["unread"] == 0
    assert (
        b.post(
            f"{API}/notifications/read", {"ids": ["not-a-uuid"]}, format="json"
        ).status_code
        == 400
    )
    assert b.get(f"{API}/notifications").data["items"][0]["kind"] == "post"


def test_partner_invite_accept_and_cheer_notify(amina, ben):
    a, b = as_client(amina), as_client(ben)
    created = a.post(f"{API}/partners", {"email": "ben@example.com"}, format="json")
    assert created.status_code == 201
    assert Notification.objects.filter(user=ben, kind="partner_invite").exists()
    b.post(f"{API}/partners/{created.data['id']}/accept")
    assert Notification.objects.filter(user=amina, kind="partner_accepted").exists()
    b.post(
        f"{API}/partners/{created.data['id']}/cheer",
        {"kind": "cheer", "message": "Go!"},
        format="json",
    )
    assert Notification.objects.filter(user=amina, kind="cheer", body="Go!").exists()


def test_feed_pages(amina, ben):
    a, b = as_client(amina), as_client(ben)
    partner(amina, ben)
    for index in range(35):
        a.post(
            f"{API}/posts",
            {"audience": "partners", "title": f"Post {index}"},
            format="json",
        )
    first = b.get(f"{API}/feed").data
    assert len(first["posts"]) == 30 and first["next_before"]
    second = b.get(f"{API}/feed", {"before": first["next_before"].isoformat()}).data
    assert len(second["posts"]) == 5


def test_erasing_one_member_keeps_everyone_elses_data(amina, ben):
    a, b = as_client(amina), as_client(ben)
    partner(amina, ben)
    gid = make_group(a)["id"]
    code = (
        a.post(f"{API}/groups/{gid}/join-link", {}, format="json")
        .data["path"]
        .split("code=")[1]
    )
    b.post(f"{API}/groups/join", {"code": code}, format="json")
    b.post(f"{API}/groups/{gid}/checkin", {"note": "Ben was here"}, format="json")
    pid = a.post(
        f"{API}/posts", {"audience": "partners", "title": "Amina's post"}, format="json"
    ).data["id"]
    b.post(f"{API}/posts/{pid}/comments", {"body": "Ben's comment"}, format="json")
    a.post(f"{API}/groups/{gid}/checkin", {"note": "Amina too"}, format="json")
    call_command("erase_user", amina.email, "--confirm", amina.email)
    # Amina's post and the comment on it (a two-party record) are gone...
    assert not Post.objects.filter(author_id=amina.pk).exists()
    assert not Comment.objects.filter(post_id=pid).exists()
    # ...Ben's group, membership and check-in post remain; the group is now his.
    assert Post.objects.filter(author=ben, kind="checkin").exists()
    member = GroupMember.objects.get(group_id=gid, user=ben)
    assert member.status == "active"
    overview = b.get(f"{API}/groups/{gid}").data
    assert [row["name"] for row in overview["members"]] == ["Ben"]
    assert overview["role"] == "organiser"
    assert (
        b.post(
            f"{API}/groups/{gid}/invite", {"email": "x@example.com"}, format="json"
        ).status_code
        == 201
    )


def test_a_member_who_left_sees_only_the_group_name(amina, ben):
    a, b = as_client(amina), as_client(ben)
    gid = make_group(a)["id"]
    code = (
        a.post(f"{API}/groups/{gid}/join-link", {}, format="json")
        .data["path"]
        .split("code=")[1]
    )
    b.post(f"{API}/groups/join", {"code": code}, format="json")
    b.post(f"{API}/groups/{gid}/leave")
    view = b.get(f"{API}/groups/{gid}").data
    assert view["membership"] == "left" and "members" not in view and "feed" not in view
    assert b.post(f"{API}/groups/{gid}/checkin", {}, format="json").status_code == 403
    assert (
        b.post(
            f"{API}/posts",
            {"audience": "group", "group": gid, "title": "x"},
            format="json",
        ).status_code
        == 400
    )


def test_anonymous_requests_are_refused(amina):
    anonymous = APIClient()
    for method, path in (
        ("get", "/feed"),
        ("get", "/groups"),
        ("post", "/posts"),
        ("get", "/notifications"),
        ("post", "/attachments"),
        ("get", "/calendar/google"),
        ("get", "/insights/compare"),
        ("get", "/reviews"),
        ("get", "/habits/today"),
    ):
        response = getattr(anonymous, method)(f"{API}{path}")
        assert response.status_code in (401, 403), (path, response.status_code)
