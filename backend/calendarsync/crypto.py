"""Encryption at rest for OAuth tokens.

The key is CHARITYOS_TOKEN_KEY (a Fernet key: ``manage.py
generate_token_key``). Without it the key is derived from SECRET_KEY, so a
SECRET_KEY rotation disconnects calendars (they reconnect in one tap).
"""

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings


def _fernet():
    key = getattr(settings, "CHARITYOS_TOKEN_KEY", "")
    if not key:
        digest = hashlib.sha256(
            b"charityos-calendar-tokens:" + settings.SECRET_KEY.encode()
        ).digest()
        key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt(value):
    return _fernet().encrypt(value.encode()).decode() if value else ""


def decrypt(value):
    if not value:
        return ""
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        return ""
