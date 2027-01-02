"""Private beta access, feedback and optional accountability partners.

* ``BetaInvite``: a code that lets one friend create an account. Only a hash
  is stored; the code is shown once to the beta admin who made it.
* ``Feedback``: bug reports and suggestions from inside the app.
* ``Partnership``: one person (the owner) shares chosen things with one
  partner, after the partner accepts. Sharing is one-directional; two
  people who want to share both ways each invite the other. The partner can
  read only what the owner switched on or selected, and can never edit the
  owner's records. Notes, reflections, journal entries and unshared goals
  and projects are never visible to a partner.
* ``Cheer``: encouragement a partner sends on a shared item.
"""

# ruff: noqa: DJ008
import uuid

from django.conf import settings
from django.db import models


class BetaInvite(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="beta_invites"
    )
    code_hash = models.CharField(max_length=64, unique=True)
    # Optional: only this email may use the invite.
    email = models.EmailField(blank=True, default="")
    note = models.CharField(max_length=120, blank=True, default="")
    max_uses = models.PositiveSmallIntegerField(default=1)
    uses = models.PositiveSmallIntegerField(default=0)
    expires_at = models.DateTimeField()
    revoked_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(uses__lte=models.F("max_uses")),
                name="community_invite_uses_within_max",
            ),
            models.CheckConstraint(
                condition=models.Q(max_uses__range=(1, 50)),
                name="community_invite_max_uses_valid",
            ),
        ]


class Feedback(models.Model):
    class Kind(models.TextChoices):
        BUG = "bug", "Something is broken"
        IDEA = "idea", "Idea or improvement"
        QUESTION = "question", "Question"
        PRAISE = "praise", "Something I like"

    class Status(models.TextChoices):
        NEW = "new", "New"
        SEEN = "seen", "Seen"
        RESOLVED = "resolved", "Resolved"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="feedback"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.BUG)
    message = models.TextField(max_length=4000)
    page = models.CharField(max_length=200, blank=True, default="")
    # Only when the person ticked "include device details".
    device = models.CharField(max_length=300, blank=True, default="")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)


class Partnership(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Invited"
        ACTIVE = "active", "Active"
        DECLINED = "declined", "Declined"
        ENDED = "ended", "Ended"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="partnerships_shared",
    )
    partner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="partnerships_received",
    )
    invited_email = models.EmailField()
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.PENDING
    )
    paused = models.BooleanField(default=False)
    share_summary = models.BooleanField(default=True)
    share_achievements = models.BooleanField(default=False)
    goals = models.ManyToManyField("growth.Goal", blank=True, related_name="+")
    weekly_reviews = models.ManyToManyField(
        "reflections.WeeklyReview", blank=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    accepted_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                "owner",
                "invited_email",
                condition=models.Q(status__in=("pending", "active")),
                name="community_partnership_one_open_per_email",
            ),
            models.CheckConstraint(
                condition=~models.Q(owner=models.F("partner")),
                name="community_partnership_not_self",
            ),
        ]


class Cheer(models.Model):
    class Kind(models.TextChoices):
        CHEER = "cheer", "Cheer"
        ENCOURAGE = "encourage", "Encouragement"
        CHECKIN = "checkin", "Check-in question"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    partnership = models.ForeignKey(
        Partnership, on_delete=models.CASCADE, related_name="cheers"
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="cheers_sent"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.CHEER)
    message = models.CharField(max_length=280, blank=True, default="")
    # What the cheer is about: "goal:<id>" or "summary".
    about = models.CharField(max_length=80, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)


# --- Group challenges ---------------------------------------------------------


class GroupChallenge(models.Model):
    """A challenge several people take on together.

    Members see only what belongs to the group: who is in it, the days each
    member checked in, and the notes they chose to post to the group. Nothing
    from anyone's private records is visible. Members are listed by name,
    never ranked (PRD: no leaderboards).
    """

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    # SET_NULL: erasing the organiser must not erase everyone else's group.
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        on_delete=models.SET_NULL,
        related_name="created_groups",
    )
    name = models.CharField(max_length=120)
    description = models.TextField(blank=True, default="")
    start_date = models.DateField()
    end_date = models.DateField()
    # How many days a week count as keeping up (7 = every day).
    days_per_week = models.PositiveSmallIntegerField(default=7)
    status = models.CharField(
        max_length=10, choices=Status.choices, default=Status.ACTIVE
    )
    # Hash of the current join code; empty when joining by link is off.
    join_code_hash = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(end_date__gte=models.F("start_date")),
                name="community_group_dates_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(days_per_week__range=(1, 7)),
                name="community_group_days_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=("active", "completed", "cancelled")),
                name="community_group_status_valid",
            ),
        ]


class GroupMember(models.Model):
    class Role(models.TextChoices):
        ORGANISER = "organiser", "Organiser"
        MEMBER = "member", "Member"

    class Status(models.TextChoices):
        INVITED = "invited", "Invited"
        ACTIVE = "active", "Taking part"
        DECLINED = "declined", "Declined"
        LEFT = "left", "Left"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(
        GroupChallenge, on_delete=models.CASCADE, related_name="members"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="group_memberships",
    )
    invited_email = models.EmailField(blank=True, default="")
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    role = models.CharField(max_length=9, choices=Role.choices, default=Role.MEMBER)
    status = models.CharField(
        max_length=8, choices=Status.choices, default=Status.INVITED
    )
    joined_at = models.DateTimeField(null=True, blank=True)
    left_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("group", "user"),
                condition=models.Q(user__isnull=False),
                name="community_group_member_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(user__isnull=False) | ~models.Q(invited_email=""),
                name="community_group_member_identified",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    status__in=("invited", "active", "declined", "left")
                ),
                name="community_group_member_status_valid",
            ),
        ]


class GroupCheckIn(models.Model):
    """A member showed up on a day; the note is posted to the group."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    group = models.ForeignKey(
        GroupChallenge, on_delete=models.CASCADE, related_name="checkins"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="group_checkins",
    )
    local_date = models.DateField()
    note = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("group", "user", "local_date"),
                name="community_group_checkin_one_per_day",
            )
        ]


# --- Sharing, kudos, comments -----------------------------------------------


class Post(models.Model):
    """Something the author chose to share: an achievement or an update.

    Visible only to the author's active, unpaused accountability partners
    (``audience=partners``) or to the active members of one group. The
    ``snapshot`` freezes what was shared, so later private edits never leak.
    """

    class Kind(models.TextChoices):
        ACHIEVEMENT = "achievement", "Achievement"
        UPDATE = "update", "Progress update"
        CHECKIN = "checkin", "Group check-in"

    class Audience(models.TextChoices):
        PARTNERS = "partners", "My accountability partners"
        GROUP = "group", "A group challenge"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="posts"
    )
    kind = models.CharField(max_length=11, choices=Kind.choices, default=Kind.UPDATE)
    audience = models.CharField(max_length=8, choices=Audience.choices)
    group = models.ForeignKey(
        GroupChallenge,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="posts",
    )
    title = models.CharField(max_length=200)
    body = models.TextField(blank=True, default="")
    subject_type = models.CharField(max_length=16, blank=True, default="")
    subject_id = models.UUIDField(null=True, blank=True)
    snapshot = models.JSONField(default=dict, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(audience="partners", group__isnull=True)
                | models.Q(audience="group", group__isnull=False),
                name="community_post_audience_matches_group",
            ),
        ]
        indexes = [
            models.Index(
                fields=("author", "-created_at"), name="community_post_author_idx"
            )
        ]


class Comment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="comments")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="comments"
    )
    body = models.CharField(max_length=1000)
    hidden_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


class Kudos(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="kudos")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("post", "user"), name="community_kudos_once"
            )
        ]


class Notification(models.Model):
    """In-app inbox. Push is sent too when the user allows it (preferences)."""

    class Kind(models.TextChoices):
        CHEER = "cheer", "Cheer"
        COMMENT = "comment", "Comment"
        KUDOS = "kudos", "Kudos"
        PARTNER_INVITE = "partner_invite", "Partner invitation"
        PARTNER_ACCEPTED = "partner_accepted", "Partner accepted"
        GROUP_INVITE = "group_invite", "Group invitation"
        GROUP_JOINED = "group_joined", "Joined a group"
        GROUP_CHECKIN = "group_checkin", "Group check-in"
        POST = "post", "New post"
        CALENDAR = "calendar", "Calendar sync"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    kind = models.CharField(max_length=16, choices=Kind.choices)
    title = models.CharField(max_length=200)
    body = models.CharField(max_length=500, blank=True, default="")
    link = models.CharField(max_length=200, blank=True, default="")
    read_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(
                fields=("user", "-created_at"), name="community_notif_user_idx"
            )
        ]
