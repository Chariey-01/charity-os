"""Files the user uploads: vision-board images, evidence, project documents.

Storage is PostgreSQL (``AttachmentBlob.data``), not object storage. The
approved $0 deployment (Cloudflare Worker -> Vercel -> Neon) has no writable
disk and no free object store that needs no card, and keeping files in the
database means the existing backups (ops/db) and ``erase_user`` cover them
with no extra machinery. Limits keep that honest: 4 MB per file (Vercel's
request limit is 4.5 MB) and a per-user quota (settings).

The bytes live in their own table so listing attachments never loads them.
"""

# ruff: noqa: DJ008
import uuid

from django.conf import settings
from django.db import models


class Attachment(models.Model):
    class Kind(models.TextChoices):
        IMAGE = "image", "Image"
        FILE = "file", "File"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="attachments"
    )
    kind = models.CharField(max_length=5, choices=Kind.choices)
    # Sniffed from the bytes and checked against the extension, never taken
    # from the browser.
    content_type = models.CharField(max_length=100)
    filename = models.CharField(max_length=160)
    byte_size = models.PositiveIntegerField()
    sha256 = models.CharField(max_length=64)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(kind__in=("image", "file")),
                name="attachments_kind_valid",
            ),
        ]
        indexes = [
            models.Index(fields=("user", "-created_at"), name="attachments_user_idx")
        ]


class AttachmentBlob(models.Model):
    attachment = models.OneToOneField(
        Attachment, primary_key=True, on_delete=models.CASCADE, related_name="blob"
    )
    data = models.BinaryField()
