"""Group challenges, sharing, kudos, comments, the activity feed and the
in-app notification inbox.

Privacy rules, enforced here and nowhere else:

* A post is visible to its author; to the author's accountability partners
  whose partnership is active and not paused (audience "partners"); or to
  the active members of its group (audience "group"). An archived post is
  visible to its author only.
* What a post shows is the snapshot taken when it was shared. Later private
  edits to the goal or task never reach anyone else.
* Nobody can change anyone else's records. A member can only check in for
  themselves, comment as themselves, and hide comments on their own posts.
* Group members see the group's name, members' names, the days each member
  checked in, and what members posted to the group. Nothing else.
"""

import hashlib
import secrets
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from .models import (
    Comment,
    GroupChallenge,
    GroupCheckIn,
    GroupMember,
    Kudos,
    Notification,
    Partnership,
    Post,
)


def display_name(user):
    if user is None:
        return "A former member"
    return user.display_name or user.email.split("@")[0]


# --- Notifications -------------------------------------------------------------------


def notify(*, user, kind, title, body="", link="", actor=None):
    """Add to ``user``'s inbox; push to their phone when they allow it."""
    if user is None or (actor is not None and actor.pk == user.pk):
        return None
    notification = Notification.objects.create(
        user=user,
        actor=actor,
        kind=kind,
        title=title[:200],
        body=body[:500],
        link=link[:200],
    )
    prefs = getattr(user, "preferences", None)
    allow_push = prefs is None or prefs.notify_social_push
    if kind == Notification.Kind.GROUP_CHECKIN and not (
        prefs and prefs.notify_group_checkins
    ):
        allow_push = False
    if allow_push:

        def send():
            from notifications.services import deliver

            try:
                deliver(
                    user,
                    key=f"social:{notification.pk}",
                    title=title,
                    body=body,
                    link=link or "#/me/notifications",
                    due_at=timezone.now(),
                )
            except Exception:  # noqa: BLE001 - a failed push never fails the action
                import logging

                logging.getLogger("charityos.social").warning(
                    "social push failed", extra={"kind": kind}
                )

        transaction.on_commit(send)
    return notification


# --- Visibility ----------------------------------------------------------------------


def sharing_owner_ids(viewer):
    """People who share with ``viewer`` right now (active, not paused)."""
    return Partnership.objects.filter(
        partner=viewer, status=Partnership.Status.ACTIVE, paused=False
    ).values_list("owner_id", flat=True)


def active_group_ids(user):
    return GroupMember.objects.filter(
        user=user, status=GroupMember.Status.ACTIVE
    ).values_list("group_id", flat=True)


def visible_posts(user):
    others = Q(archived_at__isnull=True) & (
        Q(audience=Post.Audience.PARTNERS, author_id__in=sharing_owner_ids(user))
        | Q(audience=Post.Audience.GROUP, group_id__in=active_group_ids(user))
    )
    return Post.objects.filter(Q(author=user) | others)


def can_see(user, post):
    return visible_posts(user).filter(pk=post.pk).exists()


def get_visible_post(user, post_id):
    try:
        return visible_posts(user).select_related("author", "group").get(pk=post_id)
    except (Post.DoesNotExist, ValueError, ValidationError) as exc:
        raise Post.DoesNotExist from exc


def audience_users(post):
    """Everyone except the author who can see ``post``."""
    user_model = get_user_model()
    if post.audience == Post.Audience.PARTNERS:
        ids = Partnership.objects.filter(
            owner=post.author,
            status=Partnership.Status.ACTIVE,
            paused=False,
            partner__isnull=False,
        ).values_list("partner_id", flat=True)
    else:
        ids = (
            GroupMember.objects.filter(
                group=post.group, status=GroupMember.Status.ACTIVE, user__isnull=False
            )
            .exclude(user=post.author)
            .values_list("user_id", flat=True)
        )
    return user_model.objects.filter(pk__in=list(ids))


# --- Sharing ---------------------------------------------------------------------------

SHAREABLE = (
    "goal",
    "milestone",
    "challenge",
    "accomplishment",
    "roadmap",
    "reading",
    "project",
)


def _subject_snapshot(user, subject_type, subject_id):
    from challenges.models import Challenge
    from growth.models import Goal, Milestone, Project
    from growth.services import goal_progress
    from habits.models import ReadingItem
    from records.models import Accomplishment
    from roadmaps.models import Roadmap

    models = {
        "goal": Goal,
        "milestone": Milestone,
        "challenge": Challenge,
        "accomplishment": Accomplishment,
        "roadmap": Roadmap,
        "reading": ReadingItem,
        "project": Project,
    }
    if subject_type not in models:
        raise ValidationError(
            {"subject_type": f"Share one of: {', '.join(SHAREABLE)}."}
        )
    try:
        obj = models[subject_type].objects.get(pk=subject_id, user=user)
    except (models[subject_type].DoesNotExist, ValueError, ValidationError) as exc:
        raise ValidationError({"subject_id": "Share one of your own records."}) from exc
    title = getattr(obj, "title", None) or getattr(obj, "name", "")
    snapshot = {"type": subject_type, "title": title}
    status = getattr(obj, "status", None)
    if status:
        snapshot["status"] = status
    if subject_type == "goal":
        progress = goal_progress(obj)
        snapshot.update(
            {
                "progress": progress["ratio"],
                "basis": progress["basis"],
                "milestones_done": progress["milestones_done"],
                "milestones_total": progress["milestones_total"],
            }
        )
    if subject_type == "challenge":
        total = (obj.end_date - obj.start_date).days + 1
        snapshot.update({"days": total, "start_date": obj.start_date.isoformat()})
    if subject_type == "reading":
        snapshot.update({"author": obj.author, "kind": obj.kind})
    return title, snapshot


@transaction.atomic
def share(
    *,
    user,
    audience,
    title="",
    body="",
    kind=Post.Kind.UPDATE,
    group=None,
    subject_type="",
    subject_id=None,
):
    if audience not in Post.Audience.values:
        raise ValidationError({"audience": "Share with your partners or a group."})
    if audience == Post.Audience.GROUP:
        if (
            group is None
            or not GroupMember.objects.filter(
                group=group, user=user, status=GroupMember.Status.ACTIVE
            ).exists()
        ):
            raise ValidationError({"group": "Share to a group you take part in."})
    else:
        group = None
        if not Partnership.objects.filter(
            owner=user, status=Partnership.Status.ACTIVE
        ).exists():
            raise ValidationError(
                {
                    "audience": "You have no active accountability partner to share with yet."
                }
            )
    snapshot = {}
    if subject_type:
        subject_title, snapshot = _subject_snapshot(user, subject_type, subject_id)
        title = title or subject_title
    title = (title or "").strip()
    if not title:
        raise ValidationError({"title": "Give the post a title."})
    if kind not in Post.Kind.values:
        kind = Post.Kind.UPDATE
    post = Post.objects.create(
        author=user,
        kind=kind,
        audience=audience,
        group=group,
        title=title[:200],
        body=(body or "").strip()[:4000],
        subject_type=subject_type or "",
        subject_id=subject_id if subject_type else None,
        snapshot=snapshot,
    )
    for viewer in audience_users(post):
        notify(
            user=viewer,
            kind=Notification.Kind.POST,
            title=f"{display_name(user)} shared: {post.title}",
            link=f"#/community/feed?post={post.pk}",
            actor=user,
        )
    return post


@transaction.atomic
def give_kudos(*, user, post, remove=False):
    if remove:
        Kudos.objects.filter(post=post, user=user).delete()
        return None
    if post.author_id == user.id:
        raise ValidationError({"post": "Kudos are for other people's posts."})
    try:
        with transaction.atomic():
            kudos = Kudos.objects.create(post=post, user=user)
    except IntegrityError:
        return Kudos.objects.get(post=post, user=user)
    notify(
        user=post.author,
        kind=Notification.Kind.KUDOS,
        title=f"{display_name(user)} gave kudos to “{post.title}”",
        link=f"#/community/feed?post={post.pk}",
        actor=user,
    )
    return kudos


@transaction.atomic
def comment(*, user, post, body):
    body = (body or "").strip()
    if not body:
        raise ValidationError({"body": "Write something first."})
    if len(body) > 1000:
        raise ValidationError({"body": "Keep comments under 1000 characters."})
    row = Comment.objects.create(post=post, author=user, body=body)
    recipients = {post.author_id} | set(
        post.comments.exclude(author=user)
        .filter(hidden_at__isnull=True)
        .values_list("author_id", flat=True)
    )
    recipients.discard(user.id)
    for recipient in get_user_model().objects.filter(pk__in=recipients):
        # Only people who can still see the post hear about the comment.
        if can_see(recipient, post):
            notify(
                user=recipient,
                kind=Notification.Kind.COMMENT,
                title=f"{display_name(user)} commented on “{post.title}”",
                body=body[:200],
                link=f"#/community/feed?post={post.pk}",
                actor=user,
            )
    return row


def hide_comment(*, user, comment_row):
    """The comment's author or the post's author may hide a comment."""
    if user.id not in (comment_row.author_id, comment_row.post.author_id):
        raise PermissionDenied(
            "You can hide your own comments, or comments on your posts."
        )
    if comment_row.hidden_at is None:
        comment_row.hidden_at = timezone.now()
        comment_row.save(update_fields=("hidden_at",))
    return comment_row


def post_payload(post, viewer, *, comments=3):
    kudos = list(post.kudos.select_related("user").order_by("created_at"))
    visible_comments = (
        post.comments.filter(hidden_at__isnull=True)
        .select_related("author")
        .order_by("created_at")
    )
    total = visible_comments.count()
    shown = list(visible_comments)[-comments:] if comments else list(visible_comments)
    return {
        "id": str(post.pk),
        "author": display_name(post.author),
        "mine": post.author_id == viewer.id,
        "kind": post.kind,
        "audience": post.audience,
        "group": {"id": str(post.group_id), "name": post.group.name}
        if post.group_id
        else None,
        "title": post.title,
        "body": post.body,
        "subject_type": post.subject_type,
        "snapshot": post.snapshot,
        "created_at": post.created_at,
        "archived": post.archived_at is not None,
        "kudos": len(kudos),
        "kudos_by": [display_name(k.user) for k in kudos][:20],
        "gave_kudos": any(k.user_id == viewer.id for k in kudos),
        "comments_total": total,
        "comments": [
            {
                "id": str(c.pk),
                "author": display_name(c.author),
                "mine": c.author_id == viewer.id,
                "body": c.body,
                "created_at": c.created_at,
                "can_hide": viewer.id in (c.author_id, post.author_id),
            }
            for c in shown
        ],
    }


def feed(user, *, before=None, limit=30, group=None):
    posts = visible_posts(user).select_related("author", "group")
    if group is not None:
        posts = posts.filter(group=group)
    if before is not None:
        posts = posts.filter(created_at__lt=before)
    rows = list(posts.order_by("-created_at")[:limit])
    return {
        "posts": [post_payload(post, user) for post in rows],
        "next_before": rows[-1].created_at if len(rows) == limit else None,
    }


# --- Group challenges -------------------------------------------------------------------


def _hash(code):
    return hashlib.sha256(code.encode()).hexdigest()


def membership(user, group, *statuses):
    queryset = GroupMember.objects.filter(group=group, user=user)
    if statuses:
        queryset = queryset.filter(status__in=statuses)
    return queryset.first()


def ensure_organiser(group):
    """A group with members always has an organiser: if the organiser left
    without handing over (an erased account), the longest-standing member
    takes over."""
    active = GroupMember.objects.filter(group=group, status=GroupMember.Status.ACTIVE)
    if active.filter(role=GroupMember.Role.ORGANISER).exists():
        return
    successor = active.order_by("joined_at", "created_at").first()
    if successor:
        successor.role = GroupMember.Role.ORGANISER
        successor.save(update_fields=("role",))


def require_member(user, group):
    ensure_organiser(group)
    member = membership(user, group, GroupMember.Status.ACTIVE)
    if member is None:
        raise PermissionDenied("Only people taking part in this group can see it.")
    return member


def require_organiser(user, group):
    member = require_member(user, group)
    if member.role != GroupMember.Role.ORGANISER:
        raise PermissionDenied("Only the organiser can do this.")
    return member


@transaction.atomic
def create_group(*, user, name, start_date, end_date, description="", days_per_week=7):
    name = (name or "").strip()
    if not name:
        raise ValidationError({"name": "Name the challenge."})
    if end_date < start_date:
        raise ValidationError({"end_date": "The end must be on or after the start."})
    if (end_date - start_date).days > 3 * 366:
        raise ValidationError(
            {"end_date": "Group challenges can last up to three years."}
        )
    group = GroupChallenge(
        created_by=user,
        name=name[:120],
        description=(description or "").strip(),
        start_date=start_date,
        end_date=end_date,
        days_per_week=days_per_week,
    )
    group.full_clean()
    group.save()
    GroupMember.objects.create(
        group=group,
        user=user,
        role=GroupMember.Role.ORGANISER,
        status=GroupMember.Status.ACTIVE,
        joined_at=timezone.now(),
    )
    from growth.services import record

    record(
        user=user,
        subject_type="group_challenge",
        subject=group,
        kind="created",
        title=group.name,
    )
    return group


@transaction.atomic
def invite_to_group(*, user, group, email):
    require_organiser(user, group)
    email = (email or "").strip().lower()
    if "@" not in email:
        raise ValidationError({"email": "Enter an email address."})
    if email == user.email.lower():
        raise ValidationError({"email": "You are already in this group."})
    invitee = (
        get_user_model().objects.filter(email__iexact=email, is_active=True).first()
    )
    existing = (
        GroupMember.objects.filter(group=group)
        .filter(Q(user=invitee) if invitee else Q(invited_email__iexact=email))
        .first()
    )
    if existing and existing.status in (
        GroupMember.Status.ACTIVE,
        GroupMember.Status.INVITED,
    ):
        return existing
    if existing:
        existing.status = GroupMember.Status.INVITED
        existing.invited_by = user
        existing.save(update_fields=("status", "invited_by"))
        member = existing
    else:
        member = GroupMember.objects.create(
            group=group, user=invitee, invited_email=email, invited_by=user
        )
    if invitee:
        notify(
            user=invitee,
            kind=Notification.Kind.GROUP_INVITE,
            title=f"{display_name(user)} invited you to “{group.name}”",
            link="#/community/groups",
            actor=user,
        )
    return member


def claim_email_invites(user):
    """Invitations sent to an email before that person had an account."""
    GroupMember.objects.filter(
        user__isnull=True,
        invited_email__iexact=user.email,
        status=GroupMember.Status.INVITED,
    ).update(user=user)


@transaction.atomic
def respond(*, user, group, accept):
    claim_email_invites(user)
    member = membership(user, group, GroupMember.Status.INVITED)
    if member is None:
        raise ValidationError({"group": "There is no invitation waiting for you here."})
    if group.status != GroupChallenge.Status.ACTIVE and accept:
        raise ValidationError({"group": "This group challenge has ended."})
    member.status = GroupMember.Status.ACTIVE if accept else GroupMember.Status.DECLINED
    member.joined_at = timezone.now() if accept else None
    member.save(update_fields=("status", "joined_at"))
    if accept:
        _joined(user, group)
    return member


def _joined(user, group):
    from growth.services import record

    record(
        user=user,
        subject_type="group_challenge",
        subject=group,
        kind="joined",
        title=group.name,
    )
    for other in (
        GroupMember.objects.filter(
            group=group,
            status=GroupMember.Status.ACTIVE,
            role=GroupMember.Role.ORGANISER,
        )
        .exclude(user=user)
        .select_related("user")
    ):
        notify(
            user=other.user,
            kind=Notification.Kind.GROUP_JOINED,
            title=f"{display_name(user)} joined “{group.name}”",
            link=f"#/community/groups/{group.pk}",
            actor=user,
        )


@transaction.atomic
def new_join_code(*, user, group, enabled=True):
    require_organiser(user, group)
    if not enabled:
        group.join_code_hash = ""
        group.save(update_fields=("join_code_hash", "updated_at"))
        return None
    code = secrets.token_urlsafe(12)
    group.join_code_hash = _hash(code)
    group.save(update_fields=("join_code_hash", "updated_at"))
    return code


@transaction.atomic
def join_with_code(*, user, code):
    code = (code or "").strip()
    group = (
        GroupChallenge.objects.select_for_update()
        .filter(join_code_hash=_hash(code), status=GroupChallenge.Status.ACTIVE)
        .exclude(join_code_hash="")
        .first()
        if code
        else None
    )
    if group is None:
        raise ValidationError(
            {
                "code": "This join link is not valid any more. Ask the organiser for a new one."
            }
        )
    member = GroupMember.objects.filter(group=group, user=user).first()
    if member and member.status == GroupMember.Status.ACTIVE:
        return group
    if member:
        member.status = GroupMember.Status.ACTIVE
        member.joined_at = timezone.now()
        member.left_at = None
        member.save(update_fields=("status", "joined_at", "left_at"))
    else:
        GroupMember.objects.create(
            group=group,
            user=user,
            status=GroupMember.Status.ACTIVE,
            joined_at=timezone.now(),
        )
    _joined(user, group)
    return group


@transaction.atomic
def leave(*, user, group):
    member = require_member(user, group)
    if member.role == GroupMember.Role.ORGANISER:
        others = GroupMember.objects.filter(
            group=group, status=GroupMember.Status.ACTIVE
        ).exclude(pk=member.pk)
        successor = others.order_by("joined_at").first()
        if successor:
            successor.role = GroupMember.Role.ORGANISER
            successor.save(update_fields=("role",))
    member.status = GroupMember.Status.LEFT
    member.left_at = timezone.now()
    member.role = GroupMember.Role.MEMBER
    member.save(update_fields=("status", "left_at", "role"))
    return member


@transaction.atomic
def set_group_status(*, user, group, status):
    require_organiser(user, group)
    if status not in GroupChallenge.Status.values:
        raise ValidationError({"status": "Use active, completed or cancelled."})
    group.status = status
    group.save(update_fields=("status", "updated_at"))
    if status == GroupChallenge.Status.COMPLETED:
        from growth.services import record

        for member in GroupMember.objects.filter(
            group=group, status=GroupMember.Status.ACTIVE
        ).select_related("user"):
            record(
                user=member.user,
                subject_type="group_challenge",
                subject=group,
                kind="completed",
                title=group.name,
                data={"checkins": group.checkins.filter(user=member.user).count()},
            )
    return group


@transaction.atomic
def group_check_in(*, user, group, local_date, today, note=""):
    require_member(user, group)
    if group.status != GroupChallenge.Status.ACTIVE:
        raise ValidationError({"group": "This group challenge has ended."})
    if local_date > today:
        raise ValidationError({"local_date": "Check in for today or an earlier day."})
    if not group.start_date <= local_date <= group.end_date:
        raise ValidationError({"local_date": "That day is outside the challenge."})
    if local_date < today - timedelta(days=7):
        raise ValidationError(
            {"local_date": "Check-ins can be added up to a week late."}
        )
    note = (note or "").strip()[:500]
    checkin, created = GroupCheckIn.objects.get_or_create(
        group=group, user=user, local_date=local_date, defaults={"note": note}
    )
    if not created:
        if note and note != checkin.note:
            checkin.note = note
            checkin.save(update_fields=("note",))
        return checkin
    day = (local_date - group.start_date).days + 1
    post = Post.objects.create(
        author=user,
        kind=Post.Kind.CHECKIN,
        audience=Post.Audience.GROUP,
        group=group,
        title=f"Day {day} of {group.name}",
        body=note,
        subject_type="group_challenge",
        subject_id=group.pk,
        snapshot={"type": "group_checkin", "date": local_date.isoformat(), "day": day},
    )
    for viewer in audience_users(post):
        notify(
            user=viewer,
            kind=Notification.Kind.GROUP_CHECKIN,
            title=f"{display_name(user)} checked in: {post.title}",
            link=f"#/community/groups/{group.pk}",
            actor=user,
        )
    return checkin


def group_overview(user, group, today):
    member = require_member(user, group)
    end = min(group.end_date, today)
    elapsed = max(0, (end - group.start_date).days + 1)
    counts = dict(
        GroupCheckIn.objects.filter(group=group)
        .values_list("user_id")
        .annotate(n=Count("id"))
        .values_list("user_id", "n")
    )
    mine = set(
        GroupCheckIn.objects.filter(group=group, user=user).values_list(
            "local_date", flat=True
        )
    )
    members = (
        GroupMember.objects.filter(group=group)
        .select_related("user")
        .order_by("joined_at")
    )
    week_start = today - timedelta(days=today.weekday())
    this_week = dict(
        GroupCheckIn.objects.filter(
            group=group, local_date__gte=week_start, local_date__lte=today
        )
        .values_list("user_id")
        .annotate(n=Count("id"))
        .values_list("user_id", "n")
    )
    return {
        "id": str(group.pk),
        "name": group.name,
        "description": group.description,
        "start_date": group.start_date,
        "end_date": group.end_date,
        "days_per_week": group.days_per_week,
        "status": group.status,
        "total_days": (group.end_date - group.start_date).days + 1,
        "days_elapsed": elapsed,
        "role": member.role,
        "join_link_enabled": bool(group.join_code_hash),
        "checked_in_today": today in mine,
        "my_checkins": sorted(mine),
        # Listed by name, never ranked.
        "members": sorted(
            [
                {
                    "name": display_name(m.user)
                    if m.user_id
                    else m.invited_email.split("@")[0],
                    "me": m.user_id == user.id,
                    "role": m.role,
                    "status": m.status,
                    "checkins": counts.get(m.user_id, 0),
                    "this_week": this_week.get(m.user_id, 0),
                }
                for m in members
                if m.status in (GroupMember.Status.ACTIVE, GroupMember.Status.INVITED)
            ],
            key=lambda row: row["name"].lower(),
        ),
        "feed": feed(user, group=group, limit=30)["posts"],
    }


def my_groups(user):
    claim_email_invites(user)
    rows = []
    for member in GroupMember.objects.filter(
        user=user, status__in=(GroupMember.Status.ACTIVE, GroupMember.Status.INVITED)
    ).select_related("group", "invited_by"):
        group = member.group
        rows.append(
            {
                "id": str(group.pk),
                "name": group.name,
                "description": group.description,
                "start_date": group.start_date,
                "end_date": group.end_date,
                "status": group.status,
                "membership": member.status,
                "role": member.role,
                "invited_by": display_name(member.invited_by)
                if member.invited_by_id
                else None,
                "members": group.members.filter(
                    status=GroupMember.Status.ACTIVE
                ).count(),
            }
        )
    return rows
