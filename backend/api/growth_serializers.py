from urllib.parse import urlparse

from rest_framework import serializers

from growth.models import (
    ActivityEvent,
    Goal,
    GoalCheckIn,
    JournalEntry,
    Milestone,
    Project,
    VisionItem,
    VisionRevision,
)
from growth.services import goal_progress

from .serializers import OwnedModelSerializer

STATUS_VIA_ACTION = "Change the status with POST .../status."


def _https_only(value, field):
    if value:
        parsed = urlparse(value)
        if parsed.scheme != "https" or not parsed.hostname:
            raise serializers.ValidationError({field: ["Links must use HTTPS."]})


class StatusReadOnlyMixin:
    """Status changes write history, so they go through POST .../status."""

    def to_internal_value(self, data):
        if self.instance is not None and isinstance(data, dict) and "status" in data:
            if data["status"] != getattr(self.instance, "status", None):
                raise serializers.ValidationError({"status": [STATUS_VIA_ACTION]})
        return super().to_internal_value(data)


class VisionItemSerializer(OwnedModelSerializer):
    goals_count = serializers.SerializerMethodField()
    image_src = serializers.SerializerMethodField()
    movement = serializers.SerializerMethodField()

    class Meta:
        model = VisionItem
        fields = "__all__"
        read_only_fields = (
            "user",
            "status",
            "realised_at",
            "realised_note",
            "realised_evidence_url",
            "version",
        )

    def get_goals_count(self, obj):
        return sum(1 for goal in obj.goals.all() if goal.archived_at is None)

    def validate_image_url(self, value):
        _https_only(value, "image_url")
        return value

    def get_image_src(self, obj):
        """What the board shows: the uploaded picture, else the image link."""
        if obj.image_id:
            return f"/api/v1/attachments/{obj.image_id}/content"
        return obj.image_url or None

    def get_movement(self, obj):
        from growth.services import vision_movement

        if self.context.get("skip_movement"):
            return None
        return vision_movement(obj, self.context.get("today"))

    def validate_image(self, value):
        if value is not None and value.kind != "image":
            raise serializers.ValidationError("Choose a picture (PNG, JPEG or WebP).")
        return value

    def validate_links(self, value):
        if not isinstance(value, list) or len(value) > 20:
            raise serializers.ValidationError("Use a list of at most 20 links.")
        cleaned = []
        for item in value:
            if not isinstance(item, dict) or not isinstance(item.get("url"), str):
                raise serializers.ValidationError("Each link needs a url and a label.")
            url = item["url"].strip()
            parsed = urlparse(url)
            if parsed.scheme != "https" or not parsed.hostname:
                raise serializers.ValidationError("Links must use HTTPS.")
            label = str(item.get("label") or parsed.hostname)[:80].strip()
            cleaned.append({"label": label, "url": url[:500]})
        return cleaned


class VisionRevisionSerializer(serializers.ModelSerializer):
    class Meta:
        model = VisionRevision
        exclude = ("user",)


class GoalSerializer(StatusReadOnlyMixin, OwnedModelSerializer):
    progress = serializers.SerializerMethodField()
    vision_title = serializers.SerializerMethodField()
    constraint_exclude = ("completed_at",)

    class Meta:
        model = Goal
        fields = "__all__"
        read_only_fields = ("user", "completed_at", "completion_note")

    def get_progress(self, obj):
        return goal_progress(obj, self.context.get("today"))

    def get_vision_title(self, obj):
        return obj.vision.title if obj.vision_id else None

    def validate(self, attrs):
        kind = attrs.get("kind", getattr(self.instance, "kind", Goal.Kind.QUALITATIVE))
        target = attrs.get("target_value", getattr(self.instance, "target_value", None))
        if kind == Goal.Kind.MEASURABLE and target is None:
            raise serializers.ValidationError(
                {"target_value": ["A measurable goal needs a target value."]}
            )
        return super().validate(attrs)


class GoalCheckInSerializer(serializers.ModelSerializer):
    class Meta:
        model = GoalCheckIn
        exclude = ("user",)


class MilestoneSerializer(StatusReadOnlyMixin, OwnedModelSerializer):
    tasks_total = serializers.SerializerMethodField()
    tasks_done = serializers.SerializerMethodField()
    overdue = serializers.SerializerMethodField()

    class Meta:
        model = Milestone
        fields = "__all__"
        read_only_fields = ("user", "completed_at", "completion_note")

    def _tasks(self, obj):
        return [t for t in obj.tasks.all() if t.archived_at is None]

    def get_tasks_total(self, obj):
        return len(self._tasks(obj))

    def get_tasks_done(self, obj):
        return sum(1 for t in self._tasks(obj) if t.status == "done")

    def get_overdue(self, obj):
        today = self.context.get("today")
        return bool(
            today
            and obj.target_date
            and obj.status == "open"
            and obj.target_date < today
        )

    def validate(self, attrs):
        if self.instance is not None:
            for field in ("goal", "project", "challenge"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError(
                        {
                            field: [
                                "A milestone stays with its goal, project or challenge."
                            ]
                        }
                    )
        else:
            parents = [
                f for f in ("goal", "project", "challenge") if attrs.get(f) is not None
            ]
            if len(parents) != 1:
                raise serializers.ValidationError(
                    {
                        "goal": [
                            "A milestone belongs to exactly one goal, project or challenge."
                        ]
                    }
                )
        return super().validate(attrs)


class ProjectSerializer(StatusReadOnlyMixin, OwnedModelSerializer):
    counts = serializers.SerializerMethodField()
    goal_title = serializers.SerializerMethodField()
    roadmap_title = serializers.SerializerMethodField()
    roadmap_node_title = serializers.SerializerMethodField()
    constraint_exclude = ("completed_at",)

    def get_roadmap_title(self, obj):
        return obj.roadmap.title if obj.roadmap_id else None

    def get_roadmap_node_title(self, obj):
        return obj.roadmap_node.title if obj.roadmap_node_id else None

    def validate(self, attrs):
        roadmap = attrs.get("roadmap", getattr(self.instance, "roadmap", None))
        node = attrs.get("roadmap_node", getattr(self.instance, "roadmap_node", None))
        if node is not None:
            if roadmap is None:
                attrs["roadmap"] = node.roadmap
            elif node.roadmap_id != roadmap.pk:
                raise serializers.ValidationError(
                    {"roadmap_node": ["Choose a stage of the selected roadmap."]}
                )
        return super().validate(attrs)

    class Meta:
        model = Project
        fields = "__all__"
        read_only_fields = ("user", "completed_at")

    def get_goal_title(self, obj):
        return obj.goal.title if obj.goal_id else None

    def get_counts(self, obj):
        tasks = [t for t in obj.tasks.all() if t.archived_at is None]
        milestones = [m for m in obj.milestones.all() if m.archived_at is None]
        today = self.context.get("today")
        return {
            "tasks": len(tasks),
            "open": sum(1 for t in tasks if t.status not in ("done", "cancelled")),
            "done": sum(1 for t in tasks if t.status == "done"),
            "overdue": sum(
                1
                for t in tasks
                if today
                and t.due_date
                and t.due_date < today
                and t.status not in ("done", "cancelled")
            ),
            "milestones": len(milestones),
            "milestones_done": sum(1 for m in milestones if m.status == "done"),
        }


class JournalEntrySerializer(OwnedModelSerializer):
    vision_title = serializers.SerializerMethodField()
    goal_title = serializers.SerializerMethodField()
    project_name = serializers.SerializerMethodField()
    task_title = serializers.SerializerMethodField()

    def get_vision_title(self, obj):
        return obj.vision.title if obj.vision_id else None

    def get_goal_title(self, obj):
        return obj.goal.title if obj.goal_id else None

    def get_project_name(self, obj):
        return obj.project.name if obj.project_id else None

    def get_task_title(self, obj):
        return obj.task.title if obj.task_id else None

    class Meta:
        model = JournalEntry
        fields = "__all__"
        read_only_fields = (
            "user",
            "revisions",
            "vision_title",
            "goal_title",
            "project_name",
            "task_title",
        )


class ActivityEventSerializer(serializers.ModelSerializer):
    class Meta:
        model = ActivityEvent
        exclude = ("user",)
