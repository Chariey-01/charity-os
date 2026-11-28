# ruff: noqa: DJ008
import uuid

from django.conf import settings
from django.db import models

from execution.models import FocusSession
from planning.models import Area, Task
from roadmaps.models import RoadmapNode


class Accomplishment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="accomplishments",
    )
    local_date = models.DateField()
    timezone_name = models.CharField(max_length=64)
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True, default="")
    area = models.ForeignKey(Area, null=True, blank=True, on_delete=models.RESTRICT)
    task = models.ForeignKey(Task, null=True, blank=True, on_delete=models.RESTRICT)
    session = models.ForeignKey(
        FocusSession, null=True, blank=True, on_delete=models.RESTRICT
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)


EVIDENCE_PARENTS = (
    "task",
    "session",
    "roadmap_node",
    "accomplishment",
    "goal",
    "milestone",
)


def _exactly_one(fields):
    """Q: exactly one of ``fields`` is set."""
    condition = None
    for chosen in fields:
        clause = models.Q(**{f"{name}__isnull": name != chosen for name in fields})
        condition = clause if condition is None else condition | clause
    return condition


class Evidence(models.Model):
    class Kind(models.TextChoices):
        NOTE = "note", "Note"
        URL = "url", "URL"
        GITHUB = "github", "GitHub URL"
        IMAGE = "image", "Image"
        FILE = "file", "File"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="evidence"
    )
    kind = models.CharField(max_length=10, choices=Kind.choices)
    text = models.TextField(blank=True, default="")
    url = models.URLField(blank=True, default="")
    # An uploaded photo or document (attachments app) for image/file evidence.
    attachment = models.ForeignKey(
        "attachments.Attachment",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="evidence",
    )
    task = models.ForeignKey(
        Task, null=True, blank=True, on_delete=models.RESTRICT, related_name="evidence"
    )
    session = models.ForeignKey(
        FocusSession,
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="evidence",
    )
    roadmap_node = models.ForeignKey(
        RoadmapNode,
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="evidence",
    )
    accomplishment = models.ForeignKey(
        Accomplishment,
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="evidence",
    )
    goal = models.ForeignKey(
        "growth.Goal",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="evidence",
    )
    milestone = models.ForeignKey(
        "growth.Milestone",
        null=True,
        blank=True,
        on_delete=models.RESTRICT,
        related_name="evidence",
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=_exactly_one(EVIDENCE_PARENTS),
                name="records_evidence_exactly_one_parent",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    kind__in=("note", "url", "github"), attachment__isnull=True
                )
                | models.Q(kind__in=("image", "file"), attachment__isnull=False),
                name="records_evidence_attachment_matches_kind",
            ),
        ]
