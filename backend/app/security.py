"""Envelope-style secret storage (local master key stands in for KMS) and dev sign-in tokens."""
import base64
import hashlib
import hmac
import json
import os
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import User


def _key() -> bytes:
    raw = base64.b64decode(get_settings().master_key)
    if len(raw) != 32:
        raise RuntimeError("MASTER_KEY must be 32 bytes, base64 encoded")
    return raw


def encrypt_secret(data: dict) -> bytes:
    nonce = os.urandom(12)
    return nonce + AESGCM(_key()).encrypt(nonce, json.dumps(data).encode(), None)


def decrypt_secret(blob: bytes) -> dict:
    return json.loads(AESGCM(_key()).decrypt(blob[:12], blob[12:], None))


def make_token(user_id: int, ttl_s: int = 12 * 3600) -> str:
    body = f"{user_id}.{int(time.time()) + ttl_s}"
    sig = hmac.new(_key(), body.encode(), hashlib.sha256).hexdigest()
    return f"{body}.{sig}"


def current_user(
    authorization: str = Header(default=""), x_qw_token: str = Header(default=""), db: Session = Depends(get_db)
) -> User:
    # X-QW-Token is what the web app sends, so a reverse proxy can keep the standard Authorization
    # header for its own shared login. Authorization: Bearer still works for API clients and tests.
    token = x_qw_token.strip() or authorization.removeprefix("Bearer ").strip()
    try:
        uid, exp, sig = token.split(".")
        good = hmac.new(_key(), f"{uid}.{exp}".encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, good) or int(exp) < time.time():
            raise ValueError
    except ValueError:
        raise HTTPException(401, "Not signed in")
    user = db.get(User, int(uid))
    if not user:
        raise HTTPException(401, "Not signed in")
    return user


def require_roles(*roles: str):
    def dep(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, f"This needs the role: {' or '.join(roles)}")
        return user

    return dep


require_admin = require_roles("admin")
require_editor = require_roles("admin", "editor")
