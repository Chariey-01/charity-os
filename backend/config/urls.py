from pathlib import Path

from django.conf import settings
from django.contrib import admin
from django.http import FileResponse, Http404
from django.urls import include, path


def assetlinks(_request):
    """Digital Asset Links for the Android TWA, served from the PWA build."""
    candidates = [
        Path(getattr(settings, "WHITENOISE_ROOT", "") or "")
        / ".well-known"
        / "assetlinks.json",
        Path(settings.BASE_DIR).parent
        / "frontend"
        / "dist"
        / ".well-known"
        / "assetlinks.json",
        Path(settings.BASE_DIR).parent
        / "frontend"
        / "public"
        / ".well-known"
        / "assetlinks.json",
    ]
    for candidate in candidates:
        if candidate.is_file():
            response = FileResponse(
                candidate.open("rb"), content_type="application/json"
            )
            response["Cache-Control"] = "no-cache"
            return response
    raise Http404("assetlinks.json is not available")


urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("api.urls")),
    path("api/v1/", include("health.urls")),
    path(".well-known/assetlinks.json", assetlinks),
]
