"""Recurring tasks, subtasks and task dependencies.

Recurrence
    Every occurrence of a recurring task is its own ``Task`` row with its own
    status, focus time, evidence and history. Finishing or cancelling the open
    occurrence creates the next one (``series_id`` ties them together); a
    database constraint allows only one open occurrence per series, so a
    double tap can never create two. The next due date follows the schedule,
    anchored to the first occurrence so "the 31st of every month" does not
    drift; if work is finished late, dates already in the past are skipped
    and the next occurrence is the next scheduled date from today.

Subtasks
    One level only: a subtask has a parent and cannot have subtasks itself.

Dependencies
    "Task A waits for task B". Cycles are refused. A dependency is a
    structural link and can be removed; it never blocks recording what
    actually happened.
"""

import calendar
import uuid
from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from .models import OPEN_TASK_STATUSES, PlanningEvent, Task, TaskDependency

REPEATS = ("daily", "weekdays", "weekly", "monthly", "yearly")
COPIED_FIELDS = (
    "title",
    "description",
    "area_id",
    "roadmap_item_id",
    "goal_id",
    "project_id",
    "priority",
    "estimated_minutes",
    "task_type",
    "is_deep_work_default",
    "repeat",
    "repeat_interval",
    "repeat_weekdays",
    "repeat_until",
    "series_id",
)


def _add_months(anchor, months):
    year = anchor.year + (anchor.month - 1 + months) // 12
    month = (anchor.month - 1 + months) % 12 + 1
    day = min(anchor.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def validate_rule(*, repeat, interval, weekdays, due_date, until, parent):
    errors = {}
    if repeat and repeat not in REPEATS:
        errors["repeat"] = "Choose daily, chosen weekdays, weekly, monthly or yearly."
    if repeat and due_date is None:
        errors["due_date"] = "A repeating task needs a first due date."
    if repeat and parent is not None:
        errors["repeat"] = (
            "Subtasks cannot repeat; make the parent task repeat instead."
        )
    if repeat == "weekdays":
        if (
            not isinstance(weekdays, list)
            or not weekdays
            or any(not isinstance(day, int) or not 1 <= day <= 7 for day in weekdays)
        ):
            errors["repeat_weekdays"] = "Choose at least one weekday."
    if interval is not None and not 1 <= int(interval) <= 365:
        errors["repeat_interval"] = "Use an interval from 1 to 365."
    if repeat and until and due_date and until < due_date:
        errors["repeat_until"] = "The last date must be on or after the first due date."
    if errors:
        raise ValidationError(errors)


def next_due(task, *, today, anchor=None):
    """The next scheduled due date after ``task.due_date`` that is >= today."""
    if not task.repeat or task.due_date is None:
        return None
    interval = max(1, task.repeat_interval or 1)
    anchor = anchor or task.due_date
    current = task.due_date
    step = task.occurrence
    for _ in range(3660):  # ten years of daily steps at most
        if task.repeat == "daily":
            current = current + timedelta(days=interval)
        elif task.repeat == "weekly":
            current = current + timedelta(weeks=interval)
        elif task.repeat == "weekdays":
            days = sorted(set(task.repeat_weekdays or []))
            current = current + timedelta(days=1)
            while current.isoweekday() not in days:
                current = current + timedelta(days=1)
        elif task.repeat == "monthly":
            current = _add_months(anchor, interval * step)
        elif task.repeat == "yearly":
            current = _add_months(anchor, 12 * interval * step)
        step += 1
        if task.repeat_until and current > task.repeat_until:
            return None
        if current >= today:
            return current, step
    return None


def _anchor(task):
    first = (
        Task.objects.filter(series_id=task.series_id, user=task.user, occurrence=1)
        .only("due_date")
        .first()
    )
    return first.due_date if first and first.due_date else task.due_date


def ensure_series(task):
    """Give a newly repeating task its series id (it is occurrence 1)."""
    if task.repeat and task.series_id is None:
        task.series_id = uuid.uuid4()
        task.occurrence = 1
        task.save(update_fields=("series_id", "occurrence", "updated_at"))
    return task


def spawn_next(*, user, task, today):
    """Create the next occurrence after ``task`` finished. Idempotent."""
    if not task.repeat or task.archived_at is not None or task.series_id is None:
        return None
    if Task.objects.filter(
        user=user,
        series_id=task.series_id,
        status__in=OPEN_TASK_STATUSES,
        archived_at__isnull=True,
    ).exists():
        return None
    upcoming = next_due(task, today=today, anchor=_anchor(task))
    if upcoming is None:
        return None
    due, _ = upcoming
    occurrence = (
        Task.objects.filter(user=user, series_id=task.series_id)
        .order_by("-occurrence")
        .values_list("occurrence", flat=True)
        .first()
        or task.occurrence
    ) + 1
    values = {field: getattr(task, field) for field in COPIED_FIELDS}
    milestone_id = task.milestone_id
    if milestone_id and task.milestone.status != "open":
        milestone_id = None
    try:
        with transaction.atomic():
            return Task.objects.create(
                user=user,
                **values,
                milestone_id=milestone_id,
                checklist=[{**item, "done": False} for item in task.checklist or []],
                due_date=due,
                occurrence=occurrence,
                status=Task.Status.TODO,
            )
    except IntegrityError:
        # Another request created it first (one open occurrence per series).
        return None


def is_untouched(task):
    """An occurrence nobody has worked on yet: no plan, time or evidence."""
    return not (
        task.plan_items.exists()
        or task.focus_sessions.exists()
        or task.schedule_entries.exists()
        or task.evidence.exists()
        or task.subtasks.exists()
        or PlanningEvent.objects.filter(task=task).exists()
    )


def clear_way_for_reopen(*, user, task):
    """Before reopening a finished occurrence, retire the untouched next one.

    If the next occurrence has already been worked on, reopening the old one
    would make two open occurrences, so it is refused with an explanation.
    """
    if not task.series_id:
        return
    others = (
        Task.objects.select_for_update()
        .filter(
            user=user,
            series_id=task.series_id,
            status__in=OPEN_TASK_STATUSES,
            archived_at__isnull=True,
        )
        .exclude(pk=task.pk)
    )
    for other in others:
        if not is_untouched(other):
            raise ValidationError(
                {
                    "status": "The next occurrence of this repeating task is already in "
                    "progress. Finish or cancel it before reopening this one."
                }
            )
        from .services import archive_task

        archive_task(user=user, task=other)


# --- Subtasks and dependencies --------------------------------------------------


def validate_parent(*, task, parent):
    if parent is None:
        return
    if parent.parent_id is not None:
        raise ValidationError(
            {"parent": "Subtasks go one level deep: choose a top-level task."}
        )
    if task is not None:
        if parent.pk == task.pk:
            raise ValidationError({"parent": "A task cannot be its own parent."})
        if task.subtasks.exists():
            raise ValidationError(
                {
                    "parent": "This task has subtasks of its own, so it cannot become a subtask."
                }
            )


def _reaches(start, goal_id):
    """True when ``start`` (transitively) waits for ``goal_id``."""
    seen = set()
    frontier = [start]
    while frontier:
        current = frontier.pop()
        if current == goal_id:
            return True
        if current in seen:
            continue
        seen.add(current)
        frontier.extend(
            TaskDependency.objects.filter(task_id=current).values_list(
                "blocked_by_id", flat=True
            )
        )
    return False


@transaction.atomic
def add_dependency(*, user, task, blocked_by):
    if task.user_id != user.id or blocked_by.user_id != user.id:
        raise ValidationError({"blocked_by": "Choose one of your own tasks."})
    if task.pk == blocked_by.pk:
        raise ValidationError({"blocked_by": "A task cannot wait for itself."})
    if _reaches(blocked_by.pk, task.pk):
        raise ValidationError(
            {
                "blocked_by": "That would create a loop: the other task already waits for this one."
            }
        )
    dependency, _ = TaskDependency.objects.get_or_create(
        user=user, task=task, blocked_by=blocked_by
    )
    return dependency
