"""Lightweight local prototype authentication & role-based access control (RBAC).

NOTE: Prototype demo authentication only — not a clinically certified production identity system.
Passwords are PBKDF2-SHA256 hashed; tokens are HMAC-SHA256 signed with an ephemeral or env secret.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
from dataclasses import dataclass
from typing import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_BEARER = HTTPBearer(auto_error=False)

_EPHEMERAL_SECRET = secrets.token_hex(32)


def get_signing_secret() -> str:
    """Return HMAC signing secret, failing closed if H3_REQUIRE_PROD_SECRET=1 is unmet."""
    env_secret = os.environ.get("H3_AUTH_SECRET", "").strip()
    require_prod = os.environ.get("H3_REQUIRE_PROD_SECRET", "0").strip().lower() in ("1", "true", "yes")
    if require_prod and len(env_secret) < 16:
        raise RuntimeError("H3_REQUIRE_PROD_SECRET=1 requires H3_AUTH_SECRET (>=16 chars) to be configured.")
    return env_secret or _EPHEMERAL_SECRET


# Enforce fail-closed check immediately at module import in production deployments
_RUNTIME_SECRET = get_signing_secret()


def _hash_password(password: str, salt: str) -> str:
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return dk.hex()


@dataclass(frozen=True)
class DemoUser:
    username: str
    display_name: str
    role: str
    salt: str
    password_hash: str


# Demo users for hackathon prototype (no plaintext passwords stored)
_DEMO_SALT = "zenith26_hc03_demo_salt"
DEMO_USERS: dict[str, DemoUser] = {
    "coordinator": DemoUser("coordinator", "Maya (Care Coordinator)", "care_coordinator", _DEMO_SALT, _hash_password("coord-demo-26", _DEMO_SALT)),
    "nurse1": DemoUser("nurse1", "Nurse Priya (Nurse-1)", "nurse", _DEMO_SALT, _hash_password("nurse-demo-26", _DEMO_SALT)),
    "pharmacist1": DemoUser("pharmacist1", "Dr. Arjun (Pharmacist-1)", "pharmacist", _DEMO_SALT, _hash_password("pharm-demo-26", _DEMO_SALT)),
    "reviewer": DemoUser("reviewer", "Dr. Rao (Clinical Reviewer)", "clinical_reviewer", _DEMO_SALT, _hash_password("review-demo-26", _DEMO_SALT)),
    "admin": DemoUser("admin", "System Admin", "admin", _DEMO_SALT, _hash_password("admin-demo-26", _DEMO_SALT)),
}

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "care_coordinator": {"read", "worklist:write", "workflow:write", "staff:assign", "impact:run", "onboarding:write"},
    "nurse": {"read", "workflow:write", "intervention:complete"},
    "pharmacist": {"read", "workflow:write", "intervention:approve", "intervention:complete"},
    "clinical_reviewer": {"read", "workflow:write", "intervention:approve", "worklist:approve", "audit:read", "onboarding:write"},
    "admin": {"read", "worklist:write", "worklist:approve", "workflow:write", "staff:assign", "intervention:approve", "intervention:complete", "config:write", "audit:read", "demo:reset", "impact:run", "onboarding:write"},
}


def authenticate_user(username: str, password: str) -> DemoUser | None:
    user = DEMO_USERS.get(username)
    if not user:
        return None
    cand = _hash_password(password, user.salt)
    if not hmac.compare_digest(cand, user.password_hash):
        return None
    return user


def create_access_token(user: DemoUser, ttl_seconds: int = 86400) -> str:
    payload = {
        "sub": user.username,
        "name": user.display_name,
        "role": user.role,
        "exp": int(time.time()) + ttl_seconds,
    }
    b64 = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(get_signing_secret().encode("utf-8"), b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_access_token(token: str) -> dict:
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(get_signing_secret().encode("utf-8"), b64.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(_BEARER)) -> dict:
    if creds is None or not creds.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    return verify_access_token(creds.credentials)


def require_permission(permission: str) -> Callable:
    def _dep(user: dict = Depends(get_current_user)) -> dict:
        role = user.get("role", "")
        perms = ROLE_PERMISSIONS.get(role, set())
        if permission not in perms:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{role}' lacks required permission '{permission}'.",
            )
        return user

    return _dep
