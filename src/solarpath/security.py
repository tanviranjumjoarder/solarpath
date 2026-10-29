"""Password hashing (scrypt, stdlib) and signed sessions (itsdangerous)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets

from itsdangerous import BadData, URLSafeTimedSerializer

_N, _R, _P = 2**14, 8, 1


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=_N, r=_R, p=_P)
    return "scrypt$" + base64.b64encode(salt).decode() + "$" + base64.b64encode(h).decode()


def verify_password(password: str, stored: str) -> bool:
    try:
        _, salt, h = stored.split("$")
        calc = hashlib.scrypt(password.encode(), salt=base64.b64decode(salt), n=_N, r=_R, p=_P)
        return hmac.compare_digest(calc, base64.b64decode(h))
    except ValueError:
        return False


SESSION_SECONDS = 8 * 3600  # a sign-in lasts one working day


class SessionSigner:
    def __init__(self, secret: str, max_age: int = SESSION_SECONDS):
        self._s = URLSafeTimedSerializer(secret, salt="solarpath-session")
        self.max_age = max_age

    def issue(self, user_id: int) -> tuple[str, str]:
        csrf = secrets.token_urlsafe(24)
        return self._s.dumps({"uid": user_id, "csrf": csrf}), csrf

    def read(self, token: str | None) -> dict | None:
        if not token:
            return None
        try:
            data = self._s.loads(token, max_age=self.max_age)
            if not isinstance(data, dict) or type(data.get("uid")) is not int or data["uid"] < 1:
                return None
            if not isinstance(data.get("csrf"), str) or not data["csrf"]:
                return None
            return data
        except BadData:
            return None
