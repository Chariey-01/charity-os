"""Weekly planning, reviews, habits and routines, reading, competency,
learning notes and project resources."""

from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import action, api_view
from rest_framework.response import Response

from challenges.models import Challenge
from growth.models import Goal, Project, ProjectResource
from habits import services as habit_services
from habits.models import Habit, ReadingItem, Routine
from planning.models import WeeklyOutcome, WeeklyPlan
from reflections import facts as review_facts
from reflections import reviews as review_services
from reflections.models import PeriodReview
from roadmaps.models import CompetencyAssessment, LearningNote, RoadmapNode
from roadmaps.services import assess_competency

from . import life_serializers as ls
from .archive import ArchivableMixin, NoDeleteMixin
from .growth_views import TodayContextMixin, local_today
from .views import OwnedViewSet


def _date(value, field, default=None):
    if value in (None, ""):
        return default
    try:
        return date.fromisoformat(str(value))
    except ValueError as exc:
        raise serializers.ValidationError({field: ["Use YYYY-MM-DD."]}) from exc


def _owned(model, user, value, field, required=False):
    if value in (None, ""):
        if required:
            raise serializers.ValidationError({field: ["This field is required."]})
        return None
    try:
        return model.objects.get(pk=value, user=user)
    except (model.DoesNotExist, ValueError, DjangoValidationError) as exc:
        raise serializers.ValidationError({field: ["Choose one of your own."]}) from exc


def _validation(exc):
    return serializers.ValidationError(
        getattr(exc, "message_dict", None) or {"detail": exc.messages}
    )


# --- Weekly planning -------------------------------------------------------------


def week_start_for(user, day):
    start = getattr(user, "week_starts_on", 1) or 1
    return day - timedelta(days=(day.isoweekday() - start) % 7)


class WeeklyPlanViewSet(NoDeleteMixin, OwnedViewSet):
    queryset = WeeklyPlan.objects.all()
    serializer_class = ls.WeeklyPlanSerializer
    delete_instead = (
        "edit_instead",
        "Weekly plans are kept as history; edit them instead.",
    )

    def get_queryset(self):
        return self.queryset.filter(user=self.request.user).order_by("-week_start_date")

    @action(detail=False, methods=["get"])
    def current(self, request):
        """The plan for the week containing ``date`` (default today), created
        empty on first use so the client can add outcomes to it."""
        day = _date(request.query_params.get("date"), "date", local_today(request.user))
        start = week_start_for(request.user, day)
        plan, _ = WeeklyPlan.objects.get_or_create(
            user=request.user, week_start_date=start
        )
        data = self.get_serializer(plan).data
        data["week_end_date"] = start + timedelta(days=6)
        return Response(data)

    @action(detail=True, methods=["post"])
    def outcomes(self, request, pk=None):
        plan = self.get_object()
        with transaction.atomic():
            WeeklyPlan.objects.select_for_update().get(pk=plan.pk)
            count = plan.outcomes.exclude(status="dropped").count()
            if count >= WeeklyOutcome.MAX_PER_WEEK:
                raise serializers.ValidationError(
                    {
                        "title": [
                            f"A week holds at most {WeeklyOutcome.MAX_PER_WEEK} outcomes. Drop one first."
                        ]
                    }
                )
            title = str(request.data.get("title") or "").strip()
            if not title:
                raise serializers.ValidationError({"title": ["Name the outcome."]})
            outcome = WeeklyOutcome.objects.create(
                user=request.user,
                plan=plan,
                title=title[:200],
                goal=_owned(Goal, request.user, request.data.get("goal"), "goal"),
                project=_owned(
                    Project, request.user, request.data.get("project"), "project"
                ),
                position=plan.outcomes.count(),
            )
        return Response(
            ls.WeeklyOutcomeSerializer(
                outcome, context=self.get_serializer_context()
            ).data,
            status=201,
        )


@api_view(["POST"])
def weekly_outcome_status(request, pk):
    outcome = _owned(WeeklyOutcome, request.user, str(pk), "id", required=True)
    status = str(request.data.get("status", ""))
    if status not in WeeklyOutcome.Status.values:
        raise serializers.ValidationError({"status": ["Use open, done or dropped."]})
    outcome.status = status
    outcome.closed_at = (
        None if status == "open" else (outcome.closed_at or timezone.now())
    )
    if "note" in request.data:
        outcome.note = str(request.data.get("note") or "")
    outcome.save(update_fields=("status", "closed_at", "note"))
    return Response(
        ls.WeeklyOutcomeSerializer(outcome, context={"request": request}).data
    )


# --- Reviews -----------------------------------------------------------------------


class PeriodReviewViewSet(ArchivableMixin, OwnedViewSet):
    queryset = PeriodReview.objects.all()
    serializer_class = ls.PeriodReviewSerializer

    def get_queryset(self):
        queryset = (
            self.queryset.filter(user=self.request.user)
            .select_related("goal", "project", "challenge")
            .order_by("-period_start", "-created_at")
        )
        params = self.request.query_params
        for field in ("kind", "goal", "project", "challenge"):
            if params.get(field):
                key = field if field == "kind" else f"{field}_id"
                queryset = queryset.filter(**{key: params[field]})
        return queryset

    def create(self, request):
        user = request.user
        data = request.data
        try:
            review = review_services.create_review(
                user=user,
                kind=str(data.get("kind", "")),
                today=local_today(user),
                period_start=_date(data.get("period_start"), "period_start"),
                period_end=_date(data.get("period_end"), "period_end"),
                goal=_owned(Goal, user, data.get("goal"), "goal"),
                project=_owned(Project, user, data.get("project"), "project"),
                challenge=_owned(Challenge, user, data.get("challenge"), "challenge"),
                answers=data.get("answers"),
                rating=data.get("rating") or None,
                assessment=str(data.get("assessment") or ""),
                decision=str(data.get("decision") or ""),
            )
        except review_services.ReviewExists as exc:
            return Response(
                {
                    "error": {
                        "code": "review_exists",
                        "message": "You already wrote this review. Open it to continue or revise it.",
                        "fields": {},
                    },
                    "existing": str(exc.existing.pk) if exc.existing else None,
                },
                status=409,
            )
        except DjangoValidationError as exc:
            raise _validation(exc) from exc
        return Response(self.get_serializer(review).data, status=201)

    def update(self, request, *args, **kwargs):
        review = self.get_object()
        changes = {
            key: request.data[key]
            for key in ("answers", "rating", "assessment", "decision")
            if key in request.data
        }
        try:
            review = review_services.revise_review(
                user=request.user, review=review, changes=changes
            )
        except DjangoValidationError as exc:
            raise _validation(exc) from exc
        return Response(self.get_serializer(review).data)

    partial_update = update

    @action(detail=True, methods=["post"], url_path="refresh-facts")
    def refresh_facts(self, request, pk=None):
        review = review_services.refresh_facts(
            user=request.user, review=self.get_object(), today=local_today(request.user)
        )
        return Response(self.get_serializer(review).data)

    @action(detail=False, methods=["get"])
    def prepare(self, request):
        """The facts a new review would start from, plus the questions."""
        user = request.user
        today = local_today(user)
        kind = request.query_params.get("kind", "month")
        if kind in ("month", "quarter", "half_year", "year"):
            start, end = review_facts.period_range(
                kind, _date(request.query_params.get("date"), "date", today)
            )
            facts = review_facts.period_facts(user, start, end, today)
            previous = None
            existing = PeriodReview.objects.filter(
                user=user, kind=kind, period_start=start, archived_at__isnull=True
            ).first()
            last = (
                PeriodReview.objects.filter(
                    user=user,
                    kind=kind,
                    period_start__lt=start,
                    archived_at__isnull=True,
                )
                .order_by("-period_start")
                .first()
            )
            if last:
                previous = {
                    "id": str(last.pk),
                    "title": review_services.title_for(last),
                    "change_next": (last.answers or {}).get("change_next", ""),
                }
            return Response(
                {
                    "kind": kind,
                    "period_start": start,
                    "period_end": end,
                    "facts": facts,
                    "existing": str(existing.pk) if existing else None,
                    "previous": previous,
                    "questions": ls.REVIEW_QUESTION_LIST,
                }
            )
        subject = {
            "goal": (Goal, "goal"),
            "project": (Project, "project"),
            "challenge": (Challenge, "challenge"),
        }.get(kind)
        if subject is None:
            raise serializers.ValidationError({"kind": ["Unknown review kind."]})
        obj = _owned(
            subject[0],
            user,
            request.query_params.get(subject[1]),
            subject[1],
            required=True,
        )
        end = today
        start = _date(
            request.query_params.get("start"), "start", end - timedelta(days=29)
        )
        facts = review_services.compute_facts(
            user=user,
            kind=kind,
            start=start,
            end=end,
            goal=obj if kind == "goal" else None,
            project=obj if kind == "project" else None,
            challenge=obj if kind == "challenge" else None,
            today=today,
        )
        return Response(
            {
                "kind": kind,
                "period_start": start,
                "period_end": end,
                "facts": facts,
                "questions": ls.REVIEW_QUESTION_LIST,
            }
        )

    @action(detail=False, methods=["get"])
    def due(self, request):
        today = local_today(request.user)
        goals = Goal.objects.filter(
            user=request.user,
            status="active",
            archived_at__isnull=True,
            next_review_date__lte=today,
        ).order_by("next_review_date")
        return Response(
            {
                "periods": review_services.due_reviews(request.user, today),
                "goals": [
                    {
                        "id": str(goal.pk),
                        "title": goal.title,
                        "next_review_date": goal.next_review_date,
                    }
                    for goal in goals
                ],
            }
        )


# --- Habits and routines --------------------------------------------------------------


class RoutineViewSet(ArchivableMixin, OwnedViewSet):
    queryset = Routine.objects.all()
    serializer_class = ls.RoutineSerializer

    def get_queryset(self):
        return self.queryset.filter(user=self.request.user).order_by("position", "name")


class HabitViewSet(TodayContextMixin, ArchivableMixin, OwnedViewSet):
    queryset = Habit.objects.all()
    serializer_class = ls.HabitSerializer

    def get_queryset(self):
        return (
            self.queryset.filter(user=self.request.user)
            .select_related("routine", "area")
            .order_by("routine__position", "position", "name")
        )

    def perform_create(self, serializer):
        with transaction.atomic():
            serializer.save(
                user=self.request.user,
                start_date=serializer.validated_data.get("start_date")
                or local_today(self.request.user),
            )

    @action(detail=False, methods=["get"])
    def today(self, request):
        """Today's habits grouped by routine, each with today's value, its
        consistency over the last 30 days and its current streak."""
        user = request.user
        day = _date(request.query_params.get("date"), "date", local_today(user))
        today = local_today(user)
        habits = list(self.get_queryset().filter(archived_at__isnull=True))
        start = day - timedelta(days=29)
        logs = habit_services.logs_for(
            [h.pk for h in habits], start - timedelta(days=400), day
        )
        show_streaks = getattr(
            getattr(user, "preferences", None), "show_streaks", False
        )
        rows = []
        for habit in habits:
            values = logs.get(habit.pk, {})
            rows.append(
                {
                    **self.get_serializer(habit).data,
                    "due_today": habit.status == "active"
                    and habit_services.is_due(habit, day),
                    "value": str(values[day]) if day in values else None,
                    "done": habit_services.is_done(habit, values.get(day)),
                    "consistency_30d": habit_services.consistency(
                        habit,
                        values,
                        start,
                        day,
                        today=today,
                        week_starts_on=user.week_starts_on or 1,
                    ),
                    "streak": habit_services.current_streak(habit, values, today=day)
                    if show_streaks
                    else None,
                    "week": [
                        {
                            "date": d,
                            "due": habit_services.is_due(habit, d),
                            "done": habit_services.is_done(habit, values.get(d)),
                        }
                        for d in (
                            day - timedelta(days=offset) for offset in range(6, -1, -1)
                        )
                    ],
                }
            )
        routines = ls.RoutineSerializer(
            Routine.objects.filter(user=user, archived_at__isnull=True).order_by(
                "position", "name"
            ),
            many=True,
            context=self.get_serializer_context(),
        ).data
        return Response({"date": day, "routines": routines, "habits": rows})

    @action(detail=True, methods=["post"])
    def log(self, request, pk=None):
        habit = self.get_object()
        raw = request.data.get("value")
        value = None
        if raw not in (None, ""):
            value = serializers.DecimalField(
                max_digits=8, decimal_places=2, min_value=Decimal(0)
            ).run_validation(raw)
        try:
            log = habit_services.log_habit(
                user=request.user,
                habit=habit,
                local_date=_date(
                    request.data.get("local_date"),
                    "local_date",
                    local_today(request.user),
                ),
                value=value,
                note=str(request.data.get("note") or ""),
                today=local_today(request.user),
            )
        except DjangoValidationError as exc:
            raise _validation(exc) from exc
        return Response(ls.HabitLogSerializer(log).data)

    @action(detail=True, methods=["post"])
    def pause(self, request, pk=None):
        habit = habit_services.set_paused(
            user=request.user,
            habit=self.get_object(),
            paused=True,
            today=local_today(request.user),
        )
        return Response(self.get_serializer(habit).data)

    @action(detail=True, methods=["post"])
    def resume(self, request, pk=None):
        habit = habit_services.set_paused(
            user=request.user,
            habit=self.get_object(),
            paused=False,
            today=local_today(request.user),
        )
        return Response(self.get_serializer(habit).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        """Every logged day and monthly consistency since the habit began."""
        habit = self.get_object()
        today = local_today(request.user)
        logs = habit_services.logs_for([habit.pk], habit.start_date, today).get(
            habit.pk, {}
        )
        months = []
        cursor = habit.start_date.replace(day=1)
        while cursor <= today:
            start, end = review_facts.period_range("month", cursor)
            months.append(
                {
                    "month": start,
                    **habit_services.consistency(
                        habit,
                        logs,
                        max(start, habit.start_date),
                        end,
                        today=today,
                        week_starts_on=request.user.week_starts_on or 1,
                    ),
                }
            )
            cursor = end + timedelta(days=1)
        return Response(
            {
                "habit": self.get_serializer(habit).data,
                "logs": [
                    {"date": d, "value": str(v)}
                    for d, v in sorted(logs.items(), reverse=True)
                ][:400],
                "months": months[-24:],
                "best_streak": _best_streak(habit, logs, today),
            }
        )


def _best_streak(habit, logs, today):
    best = run = 0
    day = habit.start_date
    if habit.cadence == "weekly":
        return None
    while day <= today:
        if habit_services.is_due(habit, day):
            if habit_services.is_done(habit, logs.get(day)):
                run += 1
                best = max(best, run)
            elif day < today:
                run = 0
        day += timedelta(days=1)
    return best


# --- Reading ---------------------------------------------------------------------------


class ReadingViewSet(ArchivableMixin, OwnedViewSet):
    queryset = ReadingItem.objects.all()
    serializer_class = ls.ReadingItemSerializer

    def get_queryset(self):
        queryset = self.queryset.filter(user=self.request.user).order_by("-updated_at")
        if self.request.query_params.get("status"):
            queryset = queryset.filter(status=self.request.query_params["status"])
        return queryset

    @action(detail=True, methods=["get", "post"])
    def logs(self, request, pk=None):
        item = self.get_object()
        if request.method == "POST":
            try:
                habit_services.log_reading(
                    user=request.user,
                    item=item,
                    local_date=_date(
                        request.data.get("local_date"),
                        "local_date",
                        local_today(request.user),
                    ),
                    pages=request.data.get("pages") or 0,
                    minutes=request.data.get("minutes") or 0,
                    to_page=request.data.get("to_page")
                    if request.data.get("to_page") not in (None, "")
                    else None,
                    note=str(request.data.get("note") or ""),
                    today=local_today(request.user),
                )
            except (DjangoValidationError, ValueError, TypeError) as exc:
                if isinstance(exc, DjangoValidationError):
                    raise _validation(exc) from exc
                raise serializers.ValidationError(
                    {"pages": ["Use whole numbers."]}
                ) from exc
        item.refresh_from_db()
        return Response(
            {
                "item": self.get_serializer(item).data,
                "logs": ls.ReadingLogSerializer(
                    item.logs.order_by("-local_date", "-created_at")[:100], many=True
                ).data,
            },
            status=201 if request.method == "POST" else 200,
        )

    @action(detail=True, methods=["post"])
    def status(self, request, pk=None):
        try:
            item = habit_services.set_reading_status(
                user=request.user,
                item=self.get_object(),
                status=str(request.data.get("status", "")),
                today=local_today(request.user),
                rating=request.data.get("rating") or None,
                takeaways=request.data.get("takeaways"),
            )
        except DjangoValidationError as exc:
            raise _validation(exc) from exc
        return Response(self.get_serializer(item).data)


# --- Competency and learning notes -----------------------------------------------------


class CompetencyViewSet(NoDeleteMixin, OwnedViewSet):
    """Append-only competency history. Create and read; never edit."""

    queryset = CompetencyAssessment.objects.all()
    serializer_class = ls.CompetencyAssessmentSerializer
    http_method_names = ["get", "post", "head", "options"]
    delete_instead = (
        "append_only",
        "Competency history is kept; add a new assessment instead.",
    )

    def get_queryset(self):
        queryset = (
            self.queryset.filter(user=self.request.user)
            .select_related("node")
            .order_by("-assessed_on", "-created_at")
        )
        params = self.request.query_params
        if params.get("node"):
            queryset = queryset.filter(node_id=params["node"])
        if params.get("roadmap"):
            queryset = queryset.filter(node__roadmap_id=params["roadmap"])
        return queryset

    def create(self, request):
        node = _owned(
            RoadmapNode, request.user, request.data.get("node"), "node", required=True
        )
        level = request.data.get("level")
        try:
            level = int(level)
        except (TypeError, ValueError) as exc:
            raise serializers.ValidationError(
                {"level": ["Choose a level from 0 to 4."]}
            ) from exc
        score = request.data.get("score")
        try:
            assessment = assess_competency(
                user=request.user,
                node=node,
                level=level,
                method=str(request.data.get("method") or "self"),
                score=int(score) if score not in (None, "") else None,
                note=str(request.data.get("note") or ""),
                evidence_url=str(request.data.get("evidence_url") or ""),
                assessed_on=_date(
                    request.data.get("assessed_on"),
                    "assessed_on",
                    local_today(request.user),
                ),
            )
        except DjangoValidationError as exc:
            raise _validation(exc) from exc
        except ValueError as exc:
            raise serializers.ValidationError(
                {"score": ["Use a whole number from 0 to 100."]}
            ) from exc
        return Response(self.get_serializer(assessment).data, status=201)


class LearningNoteViewSet(ArchivableMixin, OwnedViewSet):
    queryset = LearningNote.objects.all()
    serializer_class = ls.LearningNoteSerializer

    def get_queryset(self):
        queryset = self.queryset.filter(user=self.request.user).order_by(
            "-local_date", "-created_at"
        )
        params = self.request.query_params
        if params.get("node"):
            queryset = queryset.filter(node_id=params["node"])
        if params.get("roadmap"):
            queryset = queryset.filter(node__roadmap_id=params["roadmap"])
        return queryset

    def perform_create(self, serializer):
        with transaction.atomic():
            serializer.save(
                user=self.request.user,
                local_date=serializer.validated_data.get("local_date")
                or local_today(self.request.user),
            )

    def perform_update(self, serializer):
        with transaction.atomic():
            note = LearningNote.objects.select_for_update().get(
                pk=serializer.instance.pk
            )
            if (
                "node" in serializer.validated_data
                and serializer.validated_data["node"] != note.node
            ):
                raise serializers.ValidationError(
                    {"node": ["A note stays with its item."]}
                )
            if (
                "body" in serializer.validated_data
                and serializer.validated_data["body"] != note.body
            ):
                serializer.validated_data["revisions"] = [
                    *note.revisions,
                    {"body": note.body, "replaced_at": timezone.now().isoformat()},
                ]
            serializer.save()


# --- Project resources -----------------------------------------------------------------


class ProjectResourceViewSet(ArchivableMixin, OwnedViewSet):
    queryset = ProjectResource.objects.all()
    serializer_class = ls.ProjectResourceSerializer

    def get_queryset(self):
        queryset = (
            self.queryset.filter(user=self.request.user)
            .select_related("attachment")
            .order_by("position", "created_at")
        )
        if self.request.query_params.get("project"):
            queryset = queryset.filter(project_id=self.request.query_params["project"])
        return queryset

    def perform_create(self, serializer):
        try:
            with transaction.atomic():
                serializer.save(user=self.request.user)
        except IntegrityError as exc:
            raise serializers.ValidationError(
                {"url": ["Add either a link or an uploaded file."]}
            ) from exc


LIFE_ROUTES = (
    ("weekly-plans", WeeklyPlanViewSet),
    ("reviews", PeriodReviewViewSet),
    ("routines", RoutineViewSet),
    ("habits", HabitViewSet),
    ("reading", ReadingViewSet),
    ("competency", CompetencyViewSet),
    ("learning-notes", LearningNoteViewSet),
    ("project-resources", ProjectResourceViewSet),
)
