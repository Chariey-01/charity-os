"""Simple per-IP request limits for unauthenticated auth endpoints.

Login is already locked by django-axes. Sign-up and password-reset confirm
are public and invite-code / token guesses should not be unbounded.
"""

from django.core.cache import cache

from config.proxies import client_ip

WINDOW_SECONDS = 15 * 60
SIGNUP_LIMIT = 10
RESET_LIMIT = 10


def _key(kind, request):
    return f"charityos:ratelimit:{kind}:{client_ip(request) or 'unknown'}"


def too_many(kind, request, limit):
    """Count this attempt. True when the caller is over ``limit`` in the window."""
    key = _key(kind, request)
    added = cache.add(key, 1, WINDOW_SECONDS)
    if added:
        return False
    try:
        count = cache.incr(key)
    except ValueError:
        cache.set(key, 1, WINDOW_SECONDS)
        return False
    return count > limit
