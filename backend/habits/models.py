"""Personal development outside productivity: habits, routines and reading.

These records are deliberately kept apart from task and focus analytics.
Insights shows them in their own wellbeing section and never folds them into
a productivity number (PRD: no composite score).
"""

# ruff: noqa: DJ008
import uuid

from django.conf import settings
from django.db import models
from django.db.models.functions import Lower

from planning.models import Area


class Routine(models.Model):
    """An ordered group of habits done together, such as a morning routine."""

    class TimeOfDay(models.TextChoices):
        MORNING = "morning", "Morning"
        MIDDAY = "midday", "Midday"
        EVENING = "evening", "Evening"
        ANYTIME = "anytime", "Any time"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="routines"
    )
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True, default="")
    time_of_day = models.CharField(
        max_length=8, choices=TimeOfDay.choices, default=TimeOfDay.ANYTIME
    )
    position = models.PositiveIntegerField(default=0)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                "user",
                Lower("name"),
                condition=models.Q(archived_at__isnull=True),
                name="habits_routine_active_name_ci_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    time_of_day__in=("morning", "midday", "evening", "anytime")
                ),
                name="habits_routine_time_valid",
            ),
        ]


class Habit(models.Model):
    class Cadence(models.TextChoices):
        DAILY = "daily", "Every day"
        WEEKDAYS = "weekdays", "On chosen days"
        WEEKLY = "weekly", "A number of times a week"

    class Measure(models.TextChoices):
        CHECK = "check", "Done or not"
        COUNT = "count", "A count"
        MINUTES = "minutes", "Minutes"

    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="habits"
    )
    name = models.CharField(max_length=80)
    description = models.TextField(blank=True, default="")
    area = models.ForeignKey(
        Area, null=True, blank=True, on_delete=models.RESTRICT, related_name="habits"
    )
    routine = models.ForeignKey(
        Routine, null=True, blank=True, on_delete=models.RESTRICT, related_name="habits"
    )
    cadence = models.CharField(
        max_length=8, choices=Cadence.choices, default=Cadence.DAILY
    )
    # ISO weekdays (1 = Monday) for "weekdays".
    weekdays = models.JSONField(default=list, blank=True)
    # How many days a week for "weekly".
    times_per_week = models.PositiveSmallIntegerField(null=True, blank=True)
    measure = models.CharField(
        max_length=7, choices=Measure.choices, default=Measure.CHECK
    )
    # For count/minutes: the amount that counts as done on a day.
    target_value = models.DecimalField(
        max_digits=8, decimal_places=2, null=True, blank=True
    )
    unit = models.CharField(max_length=30, blank=True, default="")
    start_date = models.DateField()
    status = models.CharField(
        max_length=6, choices=Status.choices, default=Status.ACTIVE
    )
    # Paused intervals [{"from": "YYYY-MM-DD", "to": "YYYY-MM-DD" | null}]:
    # days inside them are never counted as missed.
    pauses = models.JSONField(default=list, blank=True)
    position = models.PositiveIntegerField(default=0)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                "user",
                Lower("name"),
                condition=models.Q(archived_at__isnull=True),
                name="habits_habit_active_name_ci_unique",
            ),
            models.CheckConstraint(
                condition=models.Q(cadence__in=("daily", "weekdays", "weekly")),
                name="habits_habit_cadence_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(measure__in=("check", "count", "minutes")),
                name="habits_habit_measure_valid",
            ),
            models.CheckConstraint(
                condition=~models.Q(cadence="weekly")
                | models.Q(times_per_week__range=(1, 7)),
                name="habits_habit_weekly_needs_times",
            ),
            models.CheckConstraint(
                condition=models.Q(measure="check") | models.Q(target_value__gt=0),
                name="habits_habit_amount_needs_target",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=("active", "paused")),
                name="habits_habit_status_valid",
            ),
        ]


class HabitLog(models.Model):
    """What happened with a habit on one local date. One row per day: logging
    again updates the amount, and an amount of 0 records "not done"."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    habit = models.ForeignKey(Habit, on_delete=models.RESTRICT, related_name="logs")
    local_date = models.DateField()
    value = models.DecimalField(max_digits=8, decimal_places=2, default=1)
    note = models.CharField(max_length=280, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("habit", "local_date"), name="habits_log_one_per_day"
            ),
            models.CheckConstraint(
                condition=models.Q(value__gte=0), name="habits_log_value_not_negative"
            ),
        ]
        indexes = [
            models.Index(fields=("user", "local_date"), name="habits_log_user_date_idx")
        ]


class ReadingItem(models.Model):
    class Kind(models.TextChoices):
        BOOK = "book", "Book"
        ARTICLE = "article", "Article"
        PAPER = "paper", "Paper"
        COURSE = "course", "Course"
        VIDEO = "video", "Video or talk"
        PODCAST = "podcast", "Podcast"

    class Status(models.TextChoices):
        WANT = "want", "Want to read"
        READING = "reading", "Reading"
        FINISHED = "finished", "Finished"
        ABANDONED = "abandoned", "Stopped"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reading"
    )
    title = models.CharField(max_length=200)
    author = models.CharField(max_length=160, blank=True, default="")
    kind = models.CharField(max_length=8, choices=Kind.choices, default=Kind.BOOK)
    url = models.URLField(blank=True, default="")
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.WANT)
    total_pages = models.PositiveIntegerField(null=True, blank=True)
    current_page = models.PositiveIntegerField(default=0)
    started_on = models.DateField(null=True, blank=True)
    finished_on = models.DateField(null=True, blank=True)
    rating = models.PositiveSmallIntegerField(null=True, blank=True)
    takeaways = models.TextField(blank=True, default="")
    roadmap_node = models.ForeignKey(
        "roadmaps.RoadmapNode",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="reading",
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(
                    status__in=("want", "reading", "finished", "abandoned")
                ),
                name="habits_reading_status_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(rating__isnull=True)
                | models.Q(rating__range=(1, 5)),
                name="habits_reading_rating_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(total_pages__isnull=True)
                | models.Q(current_page__lte=models.F("total_pages")),
                name="habits_reading_page_within_total",
            ),
            models.CheckConstraint(
                condition=~models.Q(status="finished")
                | models.Q(finished_on__isnull=False),
                name="habits_reading_finished_has_date",
            ),
        ]


class ReadingLog(models.Model):
    """A reading session: pages and minutes on a day. Append-only."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    item = models.ForeignKey(
        ReadingItem, on_delete=models.RESTRICT, related_name="logs"
    )
    local_date = models.DateField()
    pages = models.PositiveIntegerField(default=0)
    minutes = models.PositiveIntegerField(default=0)
    to_page = models.PositiveIntegerField(null=True, blank=True)
    note = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(pages__gt=0)
                | models.Q(minutes__gt=0)
                | ~models.Q(note=""),
                name="habits_reading_log_not_empty",
            ),
            models.CheckConstraint(
                condition=models.Q(minutes__lte=1440),
                name="habits_reading_log_minutes_valid",
            ),
        ]
