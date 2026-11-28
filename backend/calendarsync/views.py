"""Google Calendar connection, status, manual sync and conflict choices."""

from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
from django.views.decorators.http import require_GET
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from . import google, sync
from .models import CalendarLink, GoogleCalendarAccount


@api_view(["GET"])
def status_view(request):
    account = GoogleCalendarAccount.objects.filter(user=request.user).first()
    # Opening the app brings Google's changes in (at most every 2 minutes).
    if (
        account
        and request.query_params.get("refresh") == "1"
        and sync.stale_for_open(account)
    ):
        sync.sync_account(account)
    return Response(sync.status(request.user))


@api_view(["POST"])
def connect_view(request):
    if not sync.configured():
        return Response(
            {
                "error": {
                    "code": "calendar_not_configured",
                    "message": "Google Calendar is not set up on this server yet. The owner needs to add "
                    "Google OAuth credentials (docs/calendar-integration.md).",
                    "fields": {},
                }
            },
            status=503,
        )
    return Response({"auth_url": sync.authorization_url(request.session)})


@require_GET
@login_required(login_url="/#/today")
def callback_view(request):
    """Google sends the browser back here after consent."""
    if request.GET.get("error"):
        request.session.pop("google_oauth", None)
        return HttpResponseRedirect("/#/reminders?calendar=declined")
    try:
        account = sync.complete_connection(
            user=request.user,
            session=request.session,
            code=request.GET.get("code", ""),
            state=request.GET.get("state", ""),
        )
    except sync.ConnectError:
        return HttpResponseRedirect("/#/reminders?calendar=failed")
    except google.GoogleError:
        return HttpResponseRedirect("/#/reminders?calendar=unreachable")
    sync.sync_account(account)
    return HttpResponseRedirect("/#/reminders?calendar=connected")


@api_view(["POST"])
def disconnect_view(request):
    sync.disconnect(request.user)
    return Response(sync.status(request.user))


@api_view(["POST", "PATCH"])
def settings_view(request):
    account = GoogleCalendarAccount.objects.filter(user=request.user).first()
    if account is None:
        raise serializers.ValidationError(
            {"detail": ["Connect Google Calendar first."]}
        )
    if "import_new_events" in request.data:
        account.import_new_events = request.data["import_new_events"] is True
        account.save(update_fields=("import_new_events",))
    return Response(sync.status(request.user))


@api_view(["POST"])
def sync_view(request):
    account = GoogleCalendarAccount.objects.filter(user=request.user).first()
    if account is None:
        raise serializers.ValidationError(
            {"detail": ["Connect Google Calendar first."]}
        )
    if account.status == GoogleCalendarAccount.Status.REVOKED:
        raise serializers.ValidationError(
            {"detail": [account.last_error or "Reconnect Google Calendar."]}
        )
    result = sync.sync_account(account)
    return Response({**sync.status(request.user), "result": result})


@api_view(["POST"])
def resolve_view(request, pk):
    keep = request.data.get("keep")
    if keep not in ("charityos", "google"):
        raise serializers.ValidationError({"keep": ["Choose charityos or google."]})
    try:
        sync.resolve(user=request.user, link_id=pk, keep=keep)
    except CalendarLink.DoesNotExist as exc:
        from rest_framework.exceptions import NotFound

        raise NotFound() from exc
    account = GoogleCalendarAccount.objects.filter(user=request.user).first()
    if account:
        sync.sync_account(account, pull_remote=False)
    return Response(sync.status(request.user))
