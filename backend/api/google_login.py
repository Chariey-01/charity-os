"""Authorization code flow for sign-in, separate from Calendar access."""

import base64
import hashlib
import secrets
import time
from urllib.parse import urlencode, urlsplit

import requests
from django.conf import settings
from django.contrib.auth import login
from django.db import IntegrityError, transaction
from django.http import HttpResponseRedirect, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.id_token import verify_oauth2_token

from users.models import GoogleIdentity

CALLBACK = "/api/v1/auth/google/callback"


def configured():
    uri = settings.GOOGLE_LOGIN_REDIRECT_URI
    origin = uri.removesuffix(CALLBACK)
    return bool(
        settings.GOOGLE_LOGIN_CLIENT_ID
        and settings.GOOGLE_LOGIN_CLIENT_SECRET
        and uri.endswith(CALLBACK)
        and urlsplit(uri).scheme == "https"
        and origin in settings.CSRF_TRUSTED_ORIGINS
    )


@never_cache
@require_GET
@ensure_csrf_cookie
def status(request):
    linked = (
        request.user.is_authenticated
        and GoogleIdentity.objects.filter(user=request.user).exists()
    )
    return JsonResponse({"enabled": configured(), "linked": linked})


@never_cache
@require_POST
@csrf_protect
def start(request):
    if not configured():
        return JsonResponse({"enabled": False}, status=503)
    linking = request.user.is_authenticated
    if request.POST.get("intent") != ("link" if linking else "login"):
        return JsonResponse({"error": "Session changed"}, status=409)
    state, nonce, verifier = (secrets.token_urlsafe(48) for _ in range(3))
    request.session["google_login"] = {
        "state": state,
        "nonce": nonce,
        "verifier": verifier,
        "owner": str(request.user.pk) if linking else None,
        "expires": time.time() + 600,
    }
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    params = urlencode(
        {
            "client_id": settings.GOOGLE_LOGIN_CLIENT_ID,
            "redirect_uri": settings.GOOGLE_LOGIN_REDIRECT_URI,
            "response_type": "code",
            "scope": "openid email",
            "prompt": "select_account",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
        }
    )
    return JsonResponse(
        {"url": "https://accounts.google.com/o/oauth2/v2/auth?" + params}
    )


def exchange(code, verifier):
    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "code_verifier": verifier,
            "client_id": settings.GOOGLE_LOGIN_CLIENT_ID,
            "client_secret": settings.GOOGLE_LOGIN_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_LOGIN_REDIRECT_URI,
        },
        timeout=8,
        allow_redirects=False,
    )
    response.raise_for_status()
    return verify_oauth2_token(
        response.json()["id_token"], Request(), settings.GOOGLE_LOGIN_CLIENT_ID
    )


@never_cache
@require_GET
def callback(request):
    failure = HttpResponseRedirect("/#/account?google=failed")
    flow = request.session.pop("google_login", None)
    owner = str(request.user.pk) if request.user.is_authenticated else None
    if (
        not configured()
        or not flow
        or flow["owner"] != owner
        or flow["expires"] < time.time()
        or not request.GET.get("code")
        or not secrets.compare_digest(
            flow["state"].encode(), request.GET.get("state", "").encode()
        )
    ):
        return failure
    try:
        claims = exchange(request.GET["code"], flow["verifier"])
        subject = claims.get("sub")
        if (
            claims.get("nonce") != flow["nonce"]
            or claims.get("email_verified") is not True
            or not isinstance(subject, str)
            or not 1 <= len(subject) <= 255
            or claims.get("azp", settings.GOOGLE_LOGIN_CLIENT_ID)
            != settings.GOOGLE_LOGIN_CLIENT_ID
        ):
            return failure
        if owner:
            if claims.get("email", "").strip().lower() != request.user.email:
                return failure
            with transaction.atomic():
                GoogleIdentity.objects.get_or_create(user=request.user, subject=subject)
            return HttpResponseRedirect("/#/account?google=linked")
        identity = GoogleIdentity.objects.select_related("user").get(
            subject=subject, user__is_active=True
        )
    except (
        ValueError,
        KeyError,
        GoogleAuthError,
        requests.RequestException,
        IntegrityError,
        GoogleIdentity.DoesNotExist,
    ):
        return failure
    login(request, identity.user, backend="django.contrib.auth.backends.ModelBackend")
    return HttpResponseRedirect("/#/today")
