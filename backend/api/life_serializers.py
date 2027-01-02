"""Serializers for weekly plans, reviews, habits, reading, competency,
learning notes, project resources and challenge check-ins."""

from urllib.parse import urlparse

from rest_framework import serializers

from challenges.models import ChallengeCheckIn, ChallengePause
from growth.models import ProjectResource
from habits.models import Habit, HabitLog, ReadingItem, ReadingLog, Routine
from planning.models import WeeklyOutcome, WeeklyPlan
from reflections.models import REVIEW_QUESTIONS, PeriodReview
from roadmaps.models import CompetencyAssessment, LearningNote

from .serializers import OwnedModelSerializer


def https_only(value, field):
    if value:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname:
            raise serializers.ValidationError({field: ["Links must use HTTPS."]})


class WeeklyOutcomeSerializer(OwnedModelSerializer):
    goal_title = serializers.SerializerMethodField()
    project_name = serializers.SerializerMethodField()

    class Meta:
        model = WeeklyOutcome
        fields = "__all__"
        read_only_fields = ("user", "plan", "status", "closed_at")

    def get_goal_title(self, obj):
        return obj.goal.title if obj.goal_id else None

    def get_project_name(self, obj):
        return obj.project.name if obj.project_id else None


class WeeklyPlanSerializer(OwnedModelSerializer):
    outcomes = serializers.SerializerMethodField()

    class Meta:
        model = WeeklyPlan
        fields = "__all__"
        read_only_fields = ("user",)

    def get_outcomes(self, obj):
        return WeeklyOutcomeSerializer(
            obj.outcomes.select_related("goal", "project").order_by(
                "position", "created_at"
            ),
            many=True,
            context=self.context,
        ).data

    def validate_week_start_date(self, value):
        if self.instance is not None and value != self.instance.week_start_date:
            raise serializers.ValidationError("A weekly plan stays with its week.")
        return value


class PeriodReviewSerializer(serializers.ModelSerializer):
    title = serializers.SerializerMethodField()
    subject_title = serializers.SerializerMethodField()

    class Meta:
        model = PeriodReview
        exclude = ("user",)
        read_only_fields = (
            "facts",
            "version",
            "revisions",
            "archived_at",
            "period_start",
            "period_end",
            "kind",
            "goal",
            "project",
            "challenge",
        )

    def get_title(self, obj):
        from reflections.reviews import title_for

        return title_for(obj)

    def get_subject_title(self, obj):
        subject = obj.goal or obj.project or obj.challenge
        if subject is None:
            return None
        return getattr(subject, "title", None) or getattr(subject, "name", "")


REVIEW_QUESTION_LIST = [{"key": key, "label": label} for key, label in REVIEW_QUESTIONS]


class RoutineSerializer(OwnedModelSerializer):
    class Meta:
        model = Routine
        fields = "__all__"
        read_only_fields = ("user",)


class HabitSerializer(OwnedModelSerializer):
    class Meta:
        model = Habit
        fields = "__all__"
        read_only_fields = ("user", "status", "pauses")
        # Defaults to the user's today (HabitViewSet.perform_create).
        extra_kwargs = {"start_date": {"required": False}}

    def validate_weekdays(self, value):
        if not isinstance(value, list) or any(
            not isinstance(day, int) or not 1 <= day <= 7 for day in value
        ):
            raise serializers.ValidationError(
                "Use weekday numbers 1 (Monday) to 7 (Sunday)."
            )
        return sorted(set(value))

    def validate(self, attrs):
        def merged(field, default=None):
            if field in attrs:
                return attrs[field]
            return getattr(self.instance, field) if self.instance else default

        if merged("cadence", "daily") == "weekdays" and not merged("weekdays", []):
            raise serializers.ValidationError(
                {"weekdays": ["Choose at least one day."]}
            )
        if merged("cadence", "daily") == "weekly" and not merged("times_per_week"):
            raise serializers.ValidationError(
                {"times_per_week": ["How many days a week? Choose 1 to 7."]}
            )
        if merged("measure", "check") != "check" and not merged("target_value"):
            raise serializers.ValidationError(
                {"target_value": ["Set the amount that counts as done for a day."]}
            )
        return super().validate(attrs)


class HabitLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = HabitLog
        exclude = ("user",)


class ReadingItemSerializer(OwnedModelSerializer):
    class Meta:
        model = ReadingItem
        fields = "__all__"
        read_only_fields = ("user", "status", "started_on", "finished_on")

    def validate_url(self, value):
        https_only(value, "url")
        return value


class ReadingLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReadingLog
        exclude = ("user",)


class CompetencyAssessmentSerializer(serializers.ModelSerializer):
    level_label = serializers.CharField(source="get_level_display", read_only=True)
    node_title = serializers.CharField(source="node.title", read_only=True)

    class Meta:
        model = CompetencyAssessment
        exclude = ("user",)


class LearningNoteSerializer(OwnedModelSerializer):
    class Meta:
        model = LearningNote
        fields = "__all__"
        read_only_fields = ("user", "revisions")
        # Defaults to the user's today (LearningNoteViewSet.perform_create).
        extra_kwargs = {"local_date": {"required": False}}


class ProjectResourceSerializer(OwnedModelSerializer):
    attachment_url = serializers.SerializerMethodField()
    attachment_name = serializers.SerializerMethodField()

    class Meta:
        model = ProjectResource
        fields = "__all__"
        read_only_fields = ("user",)

    def get_attachment_url(self, obj):
        return (
            f"/api/v1/attachments/{obj.attachment_id}/content"
            if obj.attachment_id
            else None
        )

    def get_attachment_name(self, obj):
        return obj.attachment.filename if obj.attachment_id else None

    def validate_url(self, value):
        https_only(value, "url")
        return value

    def validate(self, attrs):
        if (
            self.instance is not None
            and "project" in attrs
            and attrs["project"] != self.instance.project
        ):
            raise serializers.ValidationError(
                {"project": ["A resource stays with its project."]}
            )
        url = attrs.get("url", getattr(self.instance, "url", ""))
        attachment = attrs.get("attachment", getattr(self.instance, "attachment", None))
        if bool(url) == bool(attachment):
            raise serializers.ValidationError(
                {"url": ["Add either a link or an uploaded file."]}
            )
        return super().validate(attrs)


class ChallengeCheckInSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChallengeCheckIn
        exclude = ("user",)


class ChallengePauseSerializer(serializers.ModelSerializer):
    class Meta:
        model = ChallengePause
        exclude = ("user",)
