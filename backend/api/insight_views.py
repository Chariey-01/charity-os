"""Comparisons over time and lifetime history.

``/insights/compare`` puts a period next to the one before it and next to the
same dates a year earlier. ``/insights/lifetime`` adds every calendar year
since the first record. All numbers come from reflections/facts.py, so they
match what reviews show; nothing is estimated and wellbeing stays separate
from productivity.
"""

from datetime import date, timedelta

from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from reflections import facts
from roadmaps.models import CompetencyAssessment, Roadmap
from scheduling.insights import _earliest_record

from .growth_views import local_today

COMPARABLE = (
    ("execution", "tasks_completed"),
    ("execution", "tasks_postponed"),
    ("execution", "focus_minutes"),
    ("execution", "planned_minutes"),
    ("execution", "actual_minutes_on_planned"),
    ("execution", "unplanned_focus_minutes"),
    ("direction", "goals_completed"),
    ("direction", "milestones_completed"),
    ("direction", "roadmap_items_completed"),
    ("direction", "competency_level_ups"),
    ("direction", "evidence_added"),
    ("direction", "accomplishments"),
    ("wellbeing", "exercise_minutes"),
    ("wellbeing", "reading_pages"),
    ("reflection", "daily_reflections"),
)


def _delta(current, other):
    rows = {}
    for section, key in COMPARABLE:
        now = current[section].get(key) or 0
        before = other[section].get(key) or 0
        rows[f"{section}.{key}"] = {
            "current": now,
            "other": before,
            "change": now - before,
            "percent": round(100 * (now - before) / before) if before else None,
        }
    return rows


def _range(request, today):
    kind = request.query_params.get("kind", "month")
    raw = request.query_params.get("date")
    try:
        anchor = date.fromisoformat(raw) if raw else today
    except ValueError as exc:
        raise serializers.ValidationError({"date": ["Use YYYY-MM-DD."]}) from exc
    if kind in ("month", "quarter", "half_year", "year"):
        start, end = facts.period_range(kind, anchor)
    elif kind in ("7d", "30d", "90d"):
        days = int(kind[:-1])
        start, end = anchor - timedelta(days=days - 1), anchor
    else:
        raise serializers.ValidationError(
            {"kind": ["Use month, quarter, half_year, year, 7d, 30d or 90d."]}
        )
    return kind, start, end


@api_view(["GET"])
def compare(request):
    user = request.user
    today = local_today(user)
    kind, start, end = _range(request, today)
    # A period still in progress is compared over the days that have happened.
    effective_end = min(end, today)
    elapsed = (effective_end - start).days
    previous_start, previous_end = facts.previous_range(start, end)
    previous_end_effective = min(previous_end, previous_start + timedelta(days=elapsed))
    year_start, year_end = facts.year_before(start, effective_end)
    current = facts.period_facts(user, start, effective_end, today)
    previous = facts.period_facts(user, previous_start, previous_end_effective, today)
    last_year = facts.period_facts(user, year_start, year_end, today)
    return Response(
        {
            "kind": kind,
            "current": current,
            "previous": previous,
            "last_year": last_year,
            "vs_previous": _delta(current, previous),
            "vs_last_year": _delta(current, last_year),
            "in_progress": end > today,
        }
    )


@api_view(["GET"])
def lifetime(request):
    user = request.user
    today = local_today(user)
    first = min(
        _earliest_record(user, today),
        user.date_joined.date() if user.date_joined else today,
    )
    years = []
    for year in range(first.year, today.year + 1):
        start = max(date(year, 1, 1), first)
        end = min(date(year, 12, 31), today)
        data = facts.period_facts(user, start, end, today)
        years.append(
            {
                "year": year,
                "start": start,
                "end": end,
                "tasks_completed": data["execution"]["tasks_completed"],
                "tasks_postponed": data["execution"]["tasks_postponed"],
                "focus_minutes": data["execution"]["focus_minutes"],
                "goals_completed": data["direction"]["goals_completed"],
                "milestones_completed": data["direction"]["milestones_completed"],
                "roadmap_items_completed": data["direction"]["roadmap_items_completed"],
                "competency_level_ups": data["direction"]["competency_level_ups"],
                "evidence_added": data["direction"]["evidence_added"],
                "accomplishments": data["direction"]["accomplishments"],
                "visions_realised": len(data["direction"]["visions_realised"]),
                "challenges_completed": len(data["direction"]["challenges_completed"]),
                "books_finished": len(data["wellbeing"]["books_finished"]),
                "reading_pages": data["wellbeing"]["reading_pages"],
                "exercise_minutes": data["wellbeing"]["exercise_minutes"],
                "daily_reflections": data["reflection"]["daily_reflections"],
            }
        )
    keys = [k for k in years[0] if k not in ("year", "start", "end")] if years else []
    totals = {key: sum(row[key] for row in years) for key in keys}
    return Response(
        {
            "since": first,
            "years": years,
            "totals": totals,
            "competency": competency_overview(user),
        }
    )


def competency_overview(user):
    """Latest level per assessed roadmap item, across every roadmap, and how
    the levels moved over time (one point per assessment month)."""
    latest = {}
    timeline = {}
    for row in (
        CompetencyAssessment.objects.filter(user=user)
        .select_related("node")
        .order_by("assessed_on", "created_at")
    ):
        latest[row.node_id] = row
        timeline.setdefault(row.assessed_on.strftime("%Y-%m"), {})[row.node_id] = (
            row.level
        )
    roadmaps = []
    for roadmap in Roadmap.objects.filter(user=user, archived_at__isnull=True):
        rows = [r for r in latest.values() if r.node.roadmap_id == roadmap.pk]
        if not rows:
            continue
        levels = [0, 0, 0, 0, 0]
        for row in rows:
            levels[row.level] += 1
        roadmaps.append(
            {
                "id": str(roadmap.pk),
                "title": roadmap.title,
                "by_level": levels,
                "assessed": len(rows),
            }
        )
    running = {}
    history = []
    for month in sorted(timeline):
        running.update(timeline[month])
        values = list(running.values())
        history.append(
            {
                "month": month,
                "assessed": len(values),
                "competent_or_better": sum(1 for v in values if v >= 3),
            }
        )
    return {"roadmaps": roadmaps, "history": history}
