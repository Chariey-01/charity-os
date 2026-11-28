# ruff: noqa: DJ008
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class DailyReflection(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="daily_reflections",
    )
    local_date = models.DateField()
    timezone_name = models.CharField(max_length=64)
    went_well = models.TextField(blank=True, default="")
    learned = models.TextField(blank=True, default="")
    improve = models.TextField(blank=True, default="")
    mood = models.PositiveSmallIntegerField(null=True, blank=True)
    closed_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("user", "local_date"), name="reflections_daily_user_date_unique"
            )
        ]


class WeeklyReview(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="weekly_reviews",
    )
    week_start_date = models.DateField()
    week_end_date = models.DateField()
    timezone_name = models.CharField(max_length=64)
    wins = models.TextField(blank=True, default="")
    lessons = models.TextField(blank=True, default="")
    next_week = models.TextField(blank=True, default="")
    closed_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    version = models.PositiveIntegerField(default=1)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("user", "week_start_date"),
                name="reflections_weekly_user_start_unique",
            )
        ]

    def clean(self):
        if self.week_start_date and self.week_start_date.isoweekday() != 1:
            raise ValidationError({"week_start_date": "Week must start on Monday."})
        if (
            self.week_start_date
            and self.week_end_date != self.week_start_date + timedelta(days=6)
        ):
            raise ValidationError({"week_end_date": "Week must end on Sunday."})


class ReflectionRevision(models.Model):
    """The words a daily reflection or weekly review had before an edit.

    Written by reflections.services.revise just before it changes the record,
    so no wording is ever silently overwritten (Phase 0C, S8).
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="reflection_revisions",
    )
    daily_reflection = models.ForeignKey(
        DailyReflection,
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="revisions",
    )
    weekly_review = models.ForeignKey(
        WeeklyReview,
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="revisions",
    )
    version = models.PositiveIntegerField()  # the version this content had
    content = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)  # when it was replaced

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    daily_reflection__isnull=False, weekly_review__isnull=True
                )
                | models.Q(daily_reflection__isnull=True, weekly_review__isnull=False),
                name="reflections_revision_one_parent",
            ),
            models.UniqueConstraint(
                fields=("daily_reflection", "version"),
                condition=models.Q(daily_reflection__isnull=False),
                name="reflections_revision_daily_version_unique",
            ),
            models.UniqueConstraint(
                fields=("weekly_review", "version"),
                condition=models.Q(weekly_review__isnull=False),
                name="reflections_revision_weekly_version_unique",
            ),
        ]


REVIEW_QUESTIONS = (
    ("planned", "What did I plan?"),
    ("completed", "What did I complete?"),
    ("learned", "What did I learn?"),
    ("improved", "What improved?"),
    ("failed", "What did not work?"),
    ("postponed", "What did I postpone, and why?"),
    ("challenged", "What challenged me?"),
    ("achieved", "What am I proud of achieving?"),
    ("evidence", "What evidence shows progress?"),
    ("change_next", "What needs to change next?"),
)
REVIEW_ANSWER_KEYS = tuple(key for key, _ in REVIEW_QUESTIONS)
PERIOD_REVIEW_KINDS = ("month", "quarter", "half_year", "year")


class PeriodReview(models.Model):
    """A structured review of a period (month to year) or of one goal,
    project or challenge.

    ``facts`` is a snapshot of what the records said when the review was
    written (planning/review_facts.py), so a later edit to a task never
    rewrites what a past review saw. Editing keeps the previous answers in
    ``revisions``; nothing is overwritten silently.
    """

    class Kind(models.TextChoices):
        MONTH = "month", "Monthly review"
        QUARTER = "quarter", "Quarterly review"
        HALF_YEAR = "half_year", "Six-month review"
        YEAR = "year", "Annual review"
        GOAL = "goal", "Goal review"
        PROJECT = "project", "Project review"
        CHALLENGE = "challenge", "Challenge review"

    class Assessment(models.TextChoices):
        NONE = "", "Not assessed"
        ON_TRACK = "on_track", "On track"
        AT_RISK = "at_risk", "At risk"
        OFF_TRACK = "off_track", "Off track"
        BLOCKED = "blocked", "Blocked"

    class Decision(models.TextChoices):
        NONE = "", "No decision"
        CONTINUE = "continue", "Continue as planned"
        ADJUST = "adjust", "Adjust the plan"
        PAUSE = "pause", "Pause"
        COMPLETE = "complete", "Mark complete"
        LET_GO = "let_go", "Let it go"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="period_reviews",
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    period_start = models.DateField()
    period_end = models.DateField()
    goal = models.ForeignKey(
        "growth.Goal",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="reviews",
    )
    project = models.ForeignKey(
        "growth.Project",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="reviews",
    )
    challenge = models.ForeignKey(
        "challenges.Challenge",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="reviews",
    )
    answers = models.JSONField(default=dict, blank=True)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    assessment = models.CharField(
        max_length=10, choices=Assessment.choices, blank=True, default=""
    )
    decision = models.CharField(
        max_length=10, choices=Decision.choices, blank=True, default=""
    )
    facts = models.JSONField(default=dict, blank=True)
    version = models.PositiveIntegerField(default=1)
    revisions = models.JSONField(default=list, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    kind__in=(
                        "month",
                        "quarter",
                        "half_year",
                        "year",
                        "goal",
                        "project",
                        "challenge",
                    )
                ),
                name="reflections_period_review_kind_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(period_end__gte=models.F("period_start")),
                name="reflections_period_review_dates_valid",
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(
                        kind__in=PERIOD_REVIEW_KINDS,
                        goal__isnull=True,
                        project__isnull=True,
                        challenge__isnull=True,
                    )
                    | models.Q(
                        kind="goal",
                        goal__isnull=False,
                        project__isnull=True,
                        challenge__isnull=True,
                    )
                    | models.Q(
                        kind="project",
                        goal__isnull=True,
                        project__isnull=False,
                        challenge__isnull=True,
                    )
                    | models.Q(
                        kind="challenge",
                        goal__isnull=True,
                        project__isnull=True,
                        challenge__isnull=False,
                    )
                ),
                name="reflections_period_review_subject_matches_kind",
            ),
            models.CheckConstraint(
                condition=models.Q(rating__isnull=True)
                | models.Q(rating__range=(1, 5)),
                name="reflections_period_review_rating_valid",
            ),
            models.UniqueConstraint(
                fields=("user", "kind", "period_start"),
                condition=models.Q(
                    archived_at__isnull=True, kind__in=PERIOD_REVIEW_KINDS
                ),
                name="reflections_one_review_per_period",
            ),
        ]
        indexes = [
            models.Index(
                fields=("user", "kind", "-period_start"), name="reflections_review_idx"
            )
        ]
