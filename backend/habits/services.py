"""Habit consistency, streaks and reading progress.

Consistency is "days done out of days the habit was due", counted only from
the habit's start date, never for paused days, and never for days that have
not happened yet. A habit done a few times a week is judged per week against
its weekly target. Nothing here is combined into a productivity score.
"""

import math
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from .models import Habit, HabitLog, ReadingItem, ReadingLog


def _parse(value):
    return date.fromisoformat(value) if isinstance(value, str) else value


def paused_on(habit, day):
    for interval in habit.pauses or []:
        start = _parse(interval.get("from"))
        end = _parse(interval.get("to")) if interval.get("to") else None
        if start and start <= day and (end is None or day <= end):
            return True
    return False


def is_due(habit, day):
    """Whether ``habit`` asks for something on ``day`` (weekly: any day)."""
    if day < habit.start_date or paused_on(habit, day):
        return False
    if habit.cadence == Habit.Cadence.WEEKDAYS:
        return day.isoweekday() in (habit.weekdays or [])
    return True


def is_done(habit, value):
    if value is None:
        return False
    value = Decimal(value)
    if habit.measure == Habit.Measure.CHECK:
        return value > 0
    return value >= (habit.target_value or Decimal(1))


def _days(start, end):
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]


def consistency(habit, logs, start, end, *, today, week_starts_on=1):
    """{"due", "done", "percent"} for local dates start..end (capped at today).

    ``logs`` maps a date to the logged value.
    """
    end = min(end, today)
    if end < start:
        return {"due": 0, "done": 0, "percent": None}
    if habit.cadence != Habit.Cadence.WEEKLY:
        due = [day for day in _days(start, end) if is_due(habit, day)]
        done = sum(1 for day in due if is_done(habit, logs.get(day)))
        return {
            "due": len(due),
            "done": done,
            "percent": round(100 * done / len(due)) if due else None,
        }
    # Weekly target: per week, the target scaled to the eligible days of the
    # week that fall in range and have happened.
    total_due = total_done = 0
    cursor = start - timedelta(days=(start.isoweekday() - week_starts_on) % 7)
    while cursor <= end:
        week = [cursor + timedelta(days=offset) for offset in range(7)]
        eligible = [day for day in week if start <= day <= end and is_due(habit, day)]
        if eligible:
            target = math.ceil((habit.times_per_week or 1) * len(eligible) / 7)
            done = sum(1 for day in eligible if is_done(habit, logs.get(day)))
            total_due += target
            total_done += min(done, target)
        cursor += timedelta(days=7)
    return {
        "due": total_due,
        "done": total_done,
        "percent": round(100 * total_done / total_due) if total_due else None,
    }


def current_streak(habit, logs, *, today):
    """Consecutive due days done, ending today (or yesterday if today is not
    logged yet). Weekly habits count consecutive weeks that met the target."""
    if habit.cadence == Habit.Cadence.WEEKLY:
        streak = 0
        week_start = today - timedelta(days=today.weekday())
        for index in range(0, 104):
            start = week_start - timedelta(weeks=index)
            days = [start + timedelta(days=offset) for offset in range(7)]
            days = [day for day in days if day <= today and is_due(habit, day)]
            done = sum(1 for day in days if is_done(habit, logs.get(day)))
            if done >= (habit.times_per_week or 1):
                streak += 1
            elif index == 0:
                continue  # this week may still be in progress
            else:
                break
        return streak
    streak = 0
    day = today
    if not is_done(habit, logs.get(today)):
        day = today - timedelta(days=1)
    for _ in range(3660):
        if day < habit.start_date:
            break
        if is_due(habit, day):
            if is_done(habit, logs.get(day)):
                streak += 1
            else:
                break
        day -= timedelta(days=1)
    return streak


def logs_for(habit_ids, start, end):
    """{habit_id: {date: value}} for the habits and dates."""
    found = {}
    for log in HabitLog.objects.filter(
        habit_id__in=habit_ids, local_date__range=(start, end)
    ):
        found.setdefault(log.habit_id, {})[log.local_date] = log.value
    return found


@transaction.atomic
def log_habit(*, user, habit, local_date, value, note="", today):
    """Record one day of a habit. Logging again replaces that day's amount."""
    if habit.user_id != user.id:
        raise ValidationError({"habit": "Choose one of your own habits."})
    if local_date > today:
        raise ValidationError(
            {"local_date": "You can log today or earlier, not the future."}
        )
    if local_date < habit.start_date:
        raise ValidationError({"local_date": "This is before the habit started."})
    if value is None:
        value = Decimal(1)
    if Decimal(value) < 0:
        raise ValidationError({"value": "Use 0 or more."})
    log, _ = HabitLog.objects.update_or_create(
        habit=habit,
        local_date=local_date,
        defaults={"user": user, "value": value, "note": (note or "")[:280]},
    )
    return log


@transaction.atomic
def set_paused(*, user, habit, paused, today):
    habit = Habit.objects.select_for_update().get(pk=habit.pk, user=user)
    pauses = list(habit.pauses or [])
    if paused and habit.status == Habit.Status.ACTIVE:
        pauses.append({"from": today.isoformat(), "to": None})
        habit.status = Habit.Status.PAUSED
    elif not paused and habit.status == Habit.Status.PAUSED:
        if pauses and pauses[-1].get("to") is None:
            # Resuming today means today counts again.
            pauses[-1]["to"] = (today - timedelta(days=1)).isoformat()
            if _parse(pauses[-1]["to"]) < _parse(pauses[-1]["from"]):
                pauses.pop()
        habit.status = Habit.Status.ACTIVE
    habit.pauses = pauses
    habit.save(update_fields=("status", "pauses", "updated_at"))
    return habit


# --- Reading --------------------------------------------------------------------


@transaction.atomic
def log_reading(
    *, user, item, local_date, pages=0, minutes=0, to_page=None, note="", today
):
    item = ReadingItem.objects.select_for_update().get(pk=item.pk, user=user)
    if local_date > today:
        raise ValidationError({"local_date": "You can log today or earlier."})
    pages = int(pages or 0)
    minutes = int(minutes or 0)
    if to_page is not None:
        to_page = int(to_page)
        if item.total_pages and to_page > item.total_pages:
            raise ValidationError(
                {"to_page": f"This book has {item.total_pages} pages."}
            )
        if to_page > item.current_page and not pages:
            pages = to_page - item.current_page
    if pages < 0 or minutes < 0 or minutes > 1440:
        raise ValidationError(
            {"pages": "Use pages and minutes of 0 or more (at most a day)."}
        )
    if not pages and not minutes and not (note or "").strip():
        raise ValidationError({"pages": "Log pages, minutes or a note."})
    log = ReadingLog.objects.create(
        user=user,
        item=item,
        local_date=local_date,
        pages=pages,
        minutes=minutes,
        to_page=to_page,
        note=note or "",
    )
    changed = []
    if to_page is not None and to_page != item.current_page:
        item.current_page = to_page
        changed.append("current_page")
    elif pages and to_page is None:
        new_page = item.current_page + pages
        item.current_page = (
            min(new_page, item.total_pages) if item.total_pages else new_page
        )
        changed.append("current_page")
    if item.status == ReadingItem.Status.WANT:
        item.status = ReadingItem.Status.READING
        item.started_on = item.started_on or local_date
        changed += ["status", "started_on"]
    if changed:
        item.save(update_fields=(*changed, "updated_at"))
    return log


@transaction.atomic
def set_reading_status(*, user, item, status, today, rating=None, takeaways=None):
    from growth.services import record

    item = ReadingItem.objects.select_for_update().get(pk=item.pk, user=user)
    if status not in ReadingItem.Status.values:
        raise ValidationError({"status": "Choose want, reading, finished or stopped."})
    previous = item.status
    item.status = status
    if status == ReadingItem.Status.READING and not item.started_on:
        item.started_on = today
    if status == ReadingItem.Status.FINISHED:
        item.finished_on = item.finished_on or today
        if item.total_pages:
            item.current_page = item.total_pages
    elif previous == ReadingItem.Status.FINISHED:
        item.finished_on = None
    if rating is not None:
        item.rating = rating
    if takeaways is not None:
        item.takeaways = takeaways
    item.full_clean(exclude=("user",))
    item.save()
    if status == ReadingItem.Status.FINISHED and previous != status:
        record(
            user=user,
            subject_type="reading",
            subject=item,
            kind="completed",
            title=item.title,
            data={"kind": item.kind, "author": item.author, "rating": item.rating},
        )
    return item
