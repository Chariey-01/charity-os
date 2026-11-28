# ruff: noqa: DJ008
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models

from planning.models import Area


class Roadmap(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        PAUSED = "paused", "Paused"
        COMPLETED = "completed", "Completed"
        # "archived" was a status until roadmaps.0002; archiving is archived_at.

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="roadmaps"
    )
    title = models.CharField(max_length=160)
    description = models.TextField(blank=True, default="")
    purpose = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")
    start_date = models.DateField(null=True, blank=True)
    target_date = models.DateField(null=True, blank=True)
    goal = models.ForeignKey(
        "growth.Goal",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="roadmaps",
    )
    area = models.ForeignKey(
        Area, null=True, blank=True, on_delete=models.RESTRICT, related_name="roadmaps"
    )
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.ACTIVE
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def progress(self):
        # Archived items have left the roadmap and do not count either way.
        items = self.nodes.filter(node_type="item", archived_at__isnull=True)
        eligible = items.exclude(state="skipped")
        total = eligible.count()
        completed = eligible.filter(state="completed").count()
        return {
            "completed_eligible_items": completed,
            "eligible_items": total,
            "skipped_items": items.filter(state="skipped").count(),
            "progress_ratio": completed / total if total else 0,
        }


class RoadmapNode(models.Model):
    class NodeType(models.TextChoices):
        SECTION = "section", "Section"
        TOPIC = "topic", "Topic"
        ITEM = "item", "Item"

    class State(models.TextChoices):
        PLANNED = "planned", "Planned"
        COMPLETED = "completed", "Completed"
        SKIPPED = "skipped", "Skipped"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="roadmap_nodes"
    )
    roadmap = models.ForeignKey(
        Roadmap, on_delete=models.RESTRICT, related_name="nodes"
    )
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="children",
    )
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True, default="")
    node_type = models.CharField(max_length=10, choices=NodeType.choices)
    state = models.CharField(
        max_length=12, choices=State.choices, default=State.PLANNED
    )
    position = models.PositiveIntegerField(default=0)
    # What "done" means for this stage or item, and the learner's own notes.
    completion_criteria = models.TextField(blank=True, default="")
    notes = models.TextField(blank=True, default="")
    completed_at = models.DateTimeField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(parent=models.F("id")),
                name="roadmaps_node_not_self_parent",
            )
        ]

    def clean(self):
        if self.parent and (
            self.parent.roadmap_id != self.roadmap_id
            or self.parent.user_id != self.user_id
        ):
            raise ValidationError({"parent": "Parent must belong to the same roadmap."})
        cursor = self.parent
        while cursor:
            if cursor.pk == self.pk:
                raise ValidationError({"parent": "A node cannot be its own ancestor."})
            cursor = cursor.parent


class RoadmapNodePrerequisite(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    node = models.ForeignKey(
        RoadmapNode, on_delete=models.CASCADE, related_name="prerequisite_edges"
    )
    prerequisite = models.ForeignKey(
        RoadmapNode, on_delete=models.CASCADE, related_name="dependent_edges"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("node", "prerequisite"), name="roadmaps_prerequisite_unique"
            ),
            models.CheckConstraint(
                condition=~models.Q(node=models.F("prerequisite")),
                name="roadmaps_prerequisite_not_self",
            ),
        ]


class RoadmapResource(models.Model):
    class Kind(models.TextChoices):
        COURSE = "course", "Course"
        DOCS = "docs", "Documentation"
        VIDEO = "video", "Video"
        ARTICLE = "article", "Article"
        BOOK = "book", "Book"
        REPO = "repo", "Repository"
        EXERCISE = "exercise", "Exercise"
        OTHER = "other", "Other"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    node = models.ForeignKey(
        RoadmapNode, on_delete=models.RESTRICT, related_name="resources"
    )
    label = models.CharField(max_length=120)
    url = models.URLField()
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.OTHER)
    notes = models.TextField(blank=True, default="")
    position = models.PositiveIntegerField(default=0)
    archived_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=("node", "position"), name="roadmaps_resource_position_unique"
            )
        ]


class CompetencyAssessment(models.Model):
    """How well the user can do what a stage or topic teaches, at one moment.

    Append-only: the latest assessment is the current level and the earlier
    ones are the competency history. Levels describe ability, not progress.
    """

    class Level(models.IntegerChoices):
        NOT_STARTED = 0, "Not started"
        AWARE = 1, "Aware: I know what it is"
        PRACTISING = 2, "Practising with help"
        COMPETENT = 3, "Competent on my own"
        PROFICIENT = 4, "Proficient: I can teach or ship it"

    class Method(models.TextChoices):
        SELF = "self", "Self-assessment"
        PROJECT = "project", "Built a project"
        EXERCISE = "exercise", "Completed exercises"
        QUIZ = "quiz", "Quiz or test"
        PEER = "peer", "Peer or mentor review"
        CERTIFICATION = "certification", "Certification or exam"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    node = models.ForeignKey(
        RoadmapNode, on_delete=models.RESTRICT, related_name="assessments"
    )
    level = models.PositiveSmallIntegerField(choices=Level.choices)
    method = models.CharField(
        max_length=14, choices=Method.choices, default=Method.SELF
    )
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    note = models.TextField(blank=True, default="")
    evidence_url = models.URLField(blank=True, default="")
    assessed_on = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(level__range=(0, 4)),
                name="roadmaps_assessment_level_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(score__isnull=True) | models.Q(score__lte=100),
                name="roadmaps_assessment_score_valid",
            ),
        ]
        indexes = [
            models.Index(
                fields=("node", "-assessed_on", "-created_at"),
                name="roadmaps_assess_node_idx",
            )
        ]


class LearningNote(models.Model):
    """Notes and reflections written while learning a roadmap item."""

    class Kind(models.TextChoices):
        NOTE = "note", "Note"
        REFLECTION = "reflection", "Reflection"
        QUESTION = "question", "Open question"
        INSIGHT = "insight", "Insight"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    node = models.ForeignKey(
        RoadmapNode, on_delete=models.RESTRICT, related_name="learning_notes"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.NOTE)
    body = models.TextField()
    local_date = models.DateField()
    # Previous wording, oldest first: [{"body", "replaced_at"}].
    revisions = models.JSONField(default=list, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
