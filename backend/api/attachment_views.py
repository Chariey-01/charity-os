"""Uploads and owner-only downloads (attachments/services.py has the rules)."""

from urllib.parse import quote

from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import HttpResponse
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response

from attachments import services
from attachments.models import Attachment

from .archive import filter_archived
from .exceptions import CodedAPIException

INLINE_TYPES = frozenset(services.IMAGE_TYPES)


class AttachmentInUse(CodedAPIException):
    status_code = 409
    default_code = "attachment_in_use"
    default_detail = (
        "This file is used by a record (a vision, evidence or a project resource). "
        "Remove it there first; history keeps its files."
    )


class AttachmentSerializer(serializers.ModelSerializer):
    url = serializers.SerializerMethodField()

    class Meta:
        model = Attachment
        exclude = ("user", "sha256")

    def get_url(self, obj):
        return f"/api/v1/attachments/{obj.pk}/content"


class AttachmentViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AttachmentSerializer
    parser_classes = [MultiPartParser]

    def get_queryset(self):
        return Attachment.objects.filter(user=self.request.user).order_by("-created_at")

    def filter_queryset(self, queryset):
        queryset = super().filter_queryset(queryset)
        if self.action == "list":
            queryset = filter_archived(
                queryset, self.request.query_params.get("archived")
            )
        return queryset

    def create(self, request):
        try:
            attachment = services.store(
                user=request.user, uploaded=request.FILES.get("file")
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(exc.message_dict) from exc
        return Response(
            {
                **self.get_serializer(attachment).data,
                "storage": self._usage(request.user),
            },
            status=201,
        )

    def destroy(self, request, pk=None):
        attachment = self.get_object()
        if services.references(attachment):
            raise AttachmentInUse()
        attachment.delete()
        return Response(status=204)

    @staticmethod
    def _usage(user):
        return {
            "used_bytes": services.used_bytes(user),
            "quota_bytes": services.quota_bytes(),
        }

    @action(detail=False, methods=["get"])
    def usage(self, request):
        return Response(
            {
                **self._usage(request.user),
                "max_file_bytes": services.max_bytes(),
                "allowed_extensions": services.ALLOWED_EXTENSIONS,
            }
        )

    @action(detail=True, methods=["get"])
    def content(self, request, pk=None):
        attachment = self.get_object()
        data = services.stored_bytes(attachment)
        response = HttpResponse(data, content_type=attachment.content_type)
        disposition = (
            "inline" if attachment.content_type in INLINE_TYPES else "attachment"
        )
        response["Content-Disposition"] = (
            f"{disposition}; filename*=UTF-8''{quote(attachment.filename)}"
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = (
            "default-src 'none'; img-src 'self'; sandbox"
        )
        response["Cross-Origin-Resource-Policy"] = "same-origin"
        # A file never changes under its id, so the owner's browser may keep
        # images briefly; other files are never stored by the browser.
        response["Cache-Control"] = (
            "private, max-age=86400" if disposition == "inline" else "private, no-store"
        )
        return response


AttachmentViewSet.http_method_names = ["get", "post", "delete", "head", "options"]
