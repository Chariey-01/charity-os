"""What the records say about a period, a goal, a project or a challenge.

Reviews store this as a snapshot when they are written, and Insights uses
the same numbers to compare a period with the one before it and with the
same dates a year earlier. Every number is counted from source records:
nothing is estimated, and archived work is not counted as active work.
Wellbeing (habits, sleep, exercise, reading) is reported in its own section
and never combined with productivity numbers.
"""

import calendar
from collections import Counter
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.db.models import Q

TITLES = 12


def local_bounds(start, end, zone):
    return (
        datetime.combine(start, time.min, tzinfo=zone),
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone),
    )


def period_range(kind, anchor):
    """(start, end) of the month, quarter, half-year or year containing ``anchor``."""
    if kind == "month":
        start = anchor.replace(day=1)
        end = anchor.replace(day=calendar.monthrange(anchor.year, anchor.month)[1])
    elif kind == "quarter":
        first = 3 * ((anchor.month - 1) // 3) + 1
        start = date(anchor.year, first, 1)
        end_month = first + 2
        end = date(
            anchor.year, end_month, calendar.monthrange(anchor.year, end_month)[1]
        )
    elif kind == "half_year":
        start = date(anchor.year, 1 if anchor.month <= 6 else 7, 1)
        end = (
            date(anchor.year, 6, 30) if anchor.month <= 6 else date(anchor.year, 12, 31)
        )
    elif kind == "year":
        start, end = date(anchor.year, 1, 1), date(anchor.year, 12, 31)
    else:
        raise ValueError(kind)
    return start, end


def previous_range(start, end):
    """The period of equal length just before ``start``..``end``."""
    length = (end - start).days + 1
    return start - timedelta(days=length), start - timedelta(days=1)


def year_before(start, end):
    def shift(day):
        try:
            return day.replace(year=day.year - 1)
        except ValueError:  # 29 February
            return day.replace(year=day.year - 1, day=28)

    return shift(start), shift(end)


def _minutes(seconds):
    return round((seconds or 0) / 60)


def _titles(rows, key="title"):
    return [row[key] if isinstance(row, dict) else row for row in rows[:TITLES]]


def execution_facts(user, start, end, zone):
    from execution.models import FocusSession
    from planning.models import PlanningEvent, Task
    from scheduling.models import ScheduleEntry

    lower, upper = local_bounds(start, end, zone)
    events = PlanningEvent.objects.filter(
        user=user, created_at__gte=lower, created_at__lt=upper
    )
    completed = [
        e.snapshot.get("title", "")
        for e in events.filter(
            Q(event_type="completed")
            | Q(event_type="status_changed", snapshot__to="done")
        ).order_by("created_at")
    ]
    cancelled = events.filter(event_type="skipped").count()
    carried = Counter(
        e.snapshot.get("title", "") for e in events.filter(event_type="carried_over")
    )
    pushed = Counter()
    for e in events.filter(event_type="due_changed"):
        before, after = e.snapshot.get("from"), e.snapshot.get("to")
        if before and after and after > before:
            pushed[e.snapshot.get("title", "")] += 1
    postponed = carried + pushed
    created = Task.objects.filter(
        user=user, created_at__gte=lower, created_at__lt=upper
    )
    sessions = FocusSession.objects.filter(
        user=user, status="completed", started_at__gte=lower, started_at__lt=upper
    )
    focus_seconds = sum(s.duration_seconds or 0 for s in sessions)
    logged_after = sessions.filter(
        corrections__reason__startswith="Logged afterwards"
    ).count()
    interrupted = sessions.filter(pauses__isnull=False).distinct().count()
    entries = ScheduleEntry.objects.filter(
        user=user, local_date__range=(start, end)
    ).exclude(status__in=("cancelled", "rescheduled"))
    planned_minutes = actual_minutes = 0
    done_entries = skipped_entries = 0
    for entry in entries:
        planned_minutes += _minutes((entry.end_at - entry.start_at).total_seconds())
        if entry.status in ("completed", "partially_completed"):
            done_entries += 1
            actual_minutes += _minutes(entry.actual_duration_seconds)
        elif entry.status == "skipped":
            skipped_entries += 1
    linked = set(
        entries.exclude(focus_session__isnull=True).values_list(
            "focus_session_id", flat=True
        )
    )
    # Focus time with no planned block behind it: unplanned work.
    unplanned_seconds = sum(
        s.duration_seconds or 0 for s in sessions if s.pk not in linked
    )
    blocked_now = Task.objects.filter(
        user=user, status="blocked", archived_at__isnull=True
    ).values_list("title", flat=True)
    return {
        "tasks_completed": len(completed),
        "tasks_completed_titles": _titles(completed),
        "tasks_cancelled": cancelled,
        "tasks_created": created.count(),
        "tasks_postponed": sum(postponed.values()),
        "postponed_titles": [title for title, _ in postponed.most_common(TITLES)],
        "repeatedly_postponed": [
            {"title": title, "times": times}
            for title, times in postponed.most_common()
            if times >= 3
        ][:TITLES],
        "focus_minutes": _minutes(focus_seconds),
        "focus_sessions": sessions.count(),
        "sessions_logged_afterwards": logged_after,
        "sessions_with_interruptions": interrupted,
        "unplanned_focus_minutes": _minutes(unplanned_seconds),
        "scheduled_blocks": entries.count(),
        "scheduled_blocks_done": done_entries,
        "scheduled_blocks_skipped": skipped_entries,
        "planned_minutes": planned_minutes,
        "actual_minutes_on_planned": actual_minutes,
        "blocked_tasks_now": list(blocked_now[:TITLES]),
    }


def direction_facts(user, start, end, zone):
    from growth.models import ActivityEvent
    from records.models import Accomplishment, Evidence

    lower, upper = local_bounds(start, end, zone)
    events = ActivityEvent.objects.filter(
        user=user, occurred_at__gte=lower, occurred_at__lt=upper
    )

    def titles(subject, kind="completed"):
        return list(
            events.filter(subject_type=subject, kind=kind)
            .order_by("occurred_at")
            .values_list("title", flat=True)
        )

    goals = titles("goal")
    milestones = titles("milestone")
    roadmap_items = titles("roadmap_item")
    accomplishments = list(
        Accomplishment.objects.filter(
            user=user, local_date__range=(start, end), archived_at__isnull=True
        ).values_list("title", flat=True)
    )
    assessed = events.filter(kind="assessed")
    level_ups = sum(
        1
        for e in assessed
        if (e.data or {}).get("level", 0) > ((e.data or {}).get("previous") or 0)
    )
    return {
        "goals_completed": len(goals),
        "goals_completed_titles": _titles(goals),
        "goals_released": events.filter(
            subject_type="goal", kind="status_changed", data__to="released"
        ).count(),
        "milestones_completed": len(milestones),
        "milestones_completed_titles": _titles(milestones),
        "visions_realised": _titles(titles("vision", "realised")),
        "projects_completed": _titles(titles("project")),
        "roadmap_items_completed": len(roadmap_items),
        "roadmaps_completed": _titles(titles("roadmap")),
        "challenges_completed": _titles(titles("challenge")),
        "competency_assessments": assessed.count(),
        "competency_level_ups": level_ups,
        "evidence_added": Evidence.objects.filter(
            user=user, created_at__gte=lower, created_at__lt=upper
        ).count(),
        "accomplishments": len(accomplishments),
        "accomplishment_titles": _titles(accomplishments),
        "goal_reviews_off_track": events.filter(
            subject_type="goal",
            kind="reviewed",
            data__assessment__in=("off_track", "blocked"),
        ).count(),
    }


def wellbeing_facts(user, start, end, zone, today):
    from habits import services as habit_services
    from habits.models import Habit, ReadingItem, ReadingLog
    from health.models import ExerciseLog, SleepLog

    lower, upper = local_bounds(start, end, zone)
    habits = list(Habit.objects.filter(user=user, archived_at__isnull=True))
    logs = habit_services.logs_for([h.pk for h in habits], start, end)
    rows = []
    for habit in habits:
        row = habit_services.consistency(
            habit,
            logs.get(habit.pk, {}),
            start,
            end,
            today=today,
            week_starts_on=getattr(user, "week_starts_on", 1) or 1,
        )
        if row["due"]:
            rows.append({"name": habit.name, **row})
    exercise = ExerciseLog.objects.filter(
        user=user, started_at__gte=lower, started_at__lt=upper, archived_at__isnull=True
    )
    exercise_minutes = sum(
        _minutes((e.ended_at - e.started_at).total_seconds())
        for e in exercise
        if e.ended_at
    )
    sleeps = list(
        SleepLog.objects.filter(
            user=user, wake_local_date__range=(start, end), archived_at__isnull=True
        )
    )
    sleep_hours = [
        (s.woke_at - s.started_at).total_seconds() / 3600 for s in sleeps if s.woke_at
    ]
    reading = ReadingLog.objects.filter(user=user, local_date__range=(start, end))
    return {
        "habits": rows,
        "exercise_sessions": exercise.count(),
        "exercise_minutes": exercise_minutes,
        "sleep_nights_logged": len(sleep_hours),
        "sleep_average_hours": round(sum(sleep_hours) / len(sleep_hours), 1)
        if sleep_hours
        else None,
        "reading_pages": sum(r.pages for r in reading),
        "reading_minutes": sum(r.minutes for r in reading),
        "books_finished": list(
            ReadingItem.objects.filter(
                user=user, status="finished", finished_on__range=(start, end)
            ).values_list("title", flat=True)[:TITLES]
        ),
    }


def reflection_facts(user, start, end):
    from reflections.models import DailyReflection, WeeklyReview

    return {
        "daily_reflections": DailyReflection.objects.filter(
            user=user, local_date__range=(start, end), archived_at__isnull=True
        ).count(),
        "weekly_reviews": WeeklyReview.objects.filter(
            user=user, week_start_date__range=(start, end), archived_at__isnull=True
        ).count(),
    }


def period_facts(user, start, end, today=None):
    zone = ZoneInfo(user.timezone)
    today = today or datetime.now(zone).date()
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "days": (end - start).days + 1,
        "complete": end < today,
        "execution": execution_facts(user, start, end, zone),
        "direction": direction_facts(user, start, end, zone),
        "wellbeing": wellbeing_facts(user, start, end, zone, today),
        "reflection": reflection_facts(user, start, end),
    }


def goal_facts(user, goal, start, end, today):
    from growth.services import goal_progress
    from planning.models import PlanningEvent

    zone = ZoneInfo(user.timezone)
    lower, upper = local_bounds(start, end, zone)
    done = PlanningEvent.objects.filter(
        user=user, task__goal=goal, created_at__gte=lower, created_at__lt=upper
    ).filter(
        Q(event_type="completed") | Q(event_type="status_changed", snapshot__to="done")
    )
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "progress": goal_progress(goal, today),
        "checkins": [
            {
                "date": c.local_date.isoformat(),
                "value": str(c.value) if c.value is not None else None,
                "note": c.note,
            }
            for c in goal.checkins.filter(local_date__range=(start, end)).order_by(
                "local_date"
            )
        ][:30],
        "milestones_completed": list(
            goal.milestones.filter(
                completed_at__gte=lower, completed_at__lt=upper
            ).values_list("title", flat=True)
        ),
        "tasks_completed": [e.snapshot.get("title", "") for e in done][:TITLES],
        "evidence_added": goal.evidence.filter(
            created_at__gte=lower, created_at__lt=upper
        ).count()
        + sum(
            m.evidence.filter(created_at__gte=lower, created_at__lt=upper).count()
            for m in goal.milestones.all()
        ),
        "waiting_on": [
            d.depends_on.title
            for d in goal.dependencies.select_related("depends_on")
            if d.depends_on.status != "completed"
        ],
    }


def project_facts(user, project, start, end, today):
    from execution.models import FocusSession
    from planning.models import PlanningEvent

    zone = ZoneInfo(user.timezone)
    lower, upper = local_bounds(start, end, zone)
    tasks = project.tasks.filter(archived_at__isnull=True)
    done = PlanningEvent.objects.filter(
        user=user, task__project=project, created_at__gte=lower, created_at__lt=upper
    ).filter(
        Q(event_type="completed") | Q(event_type="status_changed", snapshot__to="done")
    )
    open_tasks = tasks.exclude(status__in=("done", "cancelled"))
    return {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "tasks_completed": done.count(),
        "tasks_completed_titles": [e.snapshot.get("title", "") for e in done][:TITLES],
        "tasks_open": open_tasks.count(),
        "tasks_overdue": open_tasks.filter(due_date__lt=today).count(),
        "tasks_blocked": open_tasks.filter(status="blocked").count(),
        "milestones_completed": list(
            project.milestones.filter(
                completed_at__gte=lower, completed_at__lt=upper
            ).values_list("title", flat=True)
        ),
        "focus_minutes": _minutes(
            sum(
                FocusSession.objects.filter(
                    user=user,
                    task__project=project,
                    status="completed",
                    started_at__gte=lower,
                    started_at__lt=upper,
                ).values_list("duration_seconds", flat=True)
            )
        ),
    }


def challenge_facts(user, challenge, today):
    checkins = challenge.checkins.all()
    end = min(challenge.end_date, today)
    elapsed = max(0, (end - challenge.start_date).days + 1)
    paused_days = 0
    for pause in challenge.pauses.all():
        stop = pause.resumed_on or today
        paused_days += max(0, (min(stop, end) - pause.paused_on).days + 1)
    return {
        "start": challenge.start_date.isoformat(),
        "end": challenge.end_date.isoformat(),
        "days_elapsed": elapsed,
        "days_paused": paused_days,
        "checked_in": checkins.filter(done=True).count(),
        "missed": checkins.filter(done=False).count(),
        "milestones_done": challenge.milestones.filter(status="done").count(),
        "milestones_total": challenge.milestones.filter(
            archived_at__isnull=True
        ).count(),
    }
