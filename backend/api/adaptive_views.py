"""Night-before planning. Proposes a schedule and does not save it."""

from datetime import datetime
from zoneinfo import ZoneInfo

from django.utils import timezone as dj_timezone
from rest_framework.decorators import api_view
from rest_framework.response import Response

from scheduling import insights as insight_service
from scheduling.adaptive import propose_day
from scheduling.models import ScheduleEntry

from .schedule_views import parse_day


@api_view(["POST"])
def propose_schedule(request):
    """Fit new activities around one day's existing entries.

    The response is a proposal. Nothing is written, completed, or deleted.
    Existing entries are treated as fixed so a proposal cannot move them.
    """
    user = request.user
    payload = request.data if isinstance(request.data, dict) else {}
    raw_date = payload.get("date")
    local_date = insight_service.user_today(user) if not raw_date else parse_day(raw_date)
    existing = ScheduleEntry.objects.filter(user=user, local_date=local_date).exclude(
        status__in=(
            ScheduleEntry.Status.CANCELLED,
            ScheduleEntry.Status.RESCHEDULED,
        )
    )
    blocks = []
    for entry in existing:
        zone = ZoneInfo(entry.timezone_name or user.timezone or "Africa/Nairobi")
        local = dj_timezone.localtime(entry.start_at, zone)
        blocks.append(
            {
                "id": str(entry.id),
                "title": entry.title,
                "start_minute": local.hour * 60 + local.minute,
                "duration_minutes": max(5, round(entry.planned_seconds / 60)),
                "fixed": True,
                "priority": 0,
            }
        )
    for item in payload.get("add") or []:
        if not isinstance(item, dict):
            return Response({"detail": "Each added activity must be an object."}, status=400)
        try:
            start = datetime.fromisoformat(str(item["start_local"]))
            duration = int(item["duration_minutes"])
        except (KeyError, TypeError, ValueError):
            return Response(
                {"detail": "Added activities need start_local and duration_minutes."},
                status=400,
            )
        if start.tzinfo is not None:
            return Response({"detail": "start_local must be a wall-clock time without an offset."}, status=400)
        if duration < 5 or duration > 16 * 60:
            return Response({"detail": "Duration must be between 5 and 960 minutes."}, status=400)
        blocks.append(
            {
                "id": str(item.get("id") or item.get("title") or "new")[:80],
                "title": str(item.get("title") or "New activity")[:200],
                "start_minute": start.hour * 60 + start.minute,
                "duration_minutes": duration,
                "fixed": bool(item.get("fixed")),
                "priority": int(item.get("priority") or 0),
            }
        )
    proposal = propose_day(blocks)
    proposal["date"] = str(local_date)
    proposal["persisted"] = False
    return Response(proposal)
