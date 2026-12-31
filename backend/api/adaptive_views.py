"""Read-only previews. The normal entry writer rechecks conflicts under lock."""

from datetime import date
from zoneinfo import ZoneInfo

from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from scheduling import insights
from scheduling.adaptive import propose_day
from scheduling.models import ScheduleEntry

from .schedule_views import LocalDateTimeField, entries_between


class Candidate(serializers.Serializer):
    id = serializers.CharField(max_length=80, required=False)
    title = serializers.CharField(max_length=200)
    start_local = LocalDateTimeField()
    duration_minutes = serializers.IntegerField(min_value=5, max_value=960)
    priority = serializers.IntegerField(min_value=0, max_value=3, default=0)
    fixed = serializers.BooleanField(default=False)


class Preview(serializers.Serializer):
    date = serializers.DateField(required=False)
    add = Candidate(many=True, max_length=50, default=list)
    day_start = serializers.IntegerField(min_value=0, max_value=1439, default=360)
    day_end = serializers.IntegerField(min_value=1, max_value=1440, default=1320)


@api_view(["POST"])
def propose_schedule(request):
    serializer = Preview(data=request.data)
    serializer.is_valid(raise_exception=True)
    data = serializer.validated_data
    user = request.user
    day = data.get("date") or insights.user_today(user)
    if day in (date.min, date.max) or data["day_start"] >= data["day_end"]:
        raise serializers.ValidationError("Choose a valid day and a later end time.")
    zone = ZoneInfo(user.timezone)
    blocks = []
    for entry in entries_between(user, day, day).filter(
        status__in=ScheduleEntry.OPEN_STATUSES
    ):
        start = entry.start_at.astimezone(zone)
        end = entry.end_at.astimezone(zone)
        first = 0 if start.date() < day else start.hour * 60 + start.minute
        last = (
            1440
            if end.date() > day
            else end.hour * 60 + end.minute + int(bool(end.second or end.microsecond))
        )
        blocks.append(
            dict(
                id=str(entry.pk),
                title=entry.title,
                start_minute=first,
                duration_minutes=max(1, last - first),
                fixed=True,
                priority=entry.priority,
            )
        )
    ids = {block["id"] for block in blocks}
    for index, item in enumerate(data["add"]):
        start = item.pop("start_local")
        item.setdefault("id", f"candidate-{index}")
        if start.date() != day or item["id"] in ids:
            raise serializers.ValidationError(
                "Use distinct activities on the selected date."
            )
        ids.add(item["id"])
        blocks.append({**item, "start_minute": start.hour * 60 + start.minute})
    proposal = propose_day(blocks, day_start=data["day_start"], day_end=data["day_end"])
    return Response({**proposal, "date": str(day), "persisted": False})
