"""Lightweight local prototype authentication & role-based access control (RBAC).

NOTE: Prototype demo authentication only — not a clinically certified production identity system.
Account passwords are injected through environment variables. HMAC-SHA256 signs bearer tokens.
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


@dataclass(frozen=True)
class StaffAccount:
    username: str
    display_name: str
    role: str


STAFF_ACCOUNTS = {
    "registrar1": StaffAccount("registrar1", "Meera (Registration Officer)", "registration_officer"),
    "coordinator": StaffAccount("coordinator", "Maya (Care Coordinator)", "care_coordinator"),
    "nurse1": StaffAccount("nurse1", "Nurse Priya (Nurse-1)", "nurse"),
    "pharmacist1": StaffAccount("pharmacist1", "Dr. Arjun (Pharmacist-1)", "pharmacist"),
    "reviewer": StaffAccount("reviewer", "Dr. Rao (Clinical Reviewer)", "clinical_reviewer"),
    "admin": StaffAccount("admin", "System Admin", "admin"),
}


ROLE_PERMISSIONS: dict[str, set[str]] = {
    "registration_officer": {
        "read",
        "onboarding:write",
        "documents:read",
        "documents:write",
        "enrollment:manage",
    },
    "care_coordinator": {
        "read",
        "worklist:write",
        "workflow:write",
        "staff:assign",
        "impact:run",
        "onboarding:write",
        "documents:read",
        "documents:write",
        "enrollment:manage",
    },
    "nurse": {"read", "worklist:write", "workflow:write", "intervention:complete", "documents:read"},
    "pharmacist": {"read", "worklist:write", "workflow:write", "intervention:approve", "intervention:complete", "documents:read"},
    "clinical_reviewer": {
        "read",
        "workflow:write",
        "intervention:approve",
        "worklist:approve",
        "audit:read",
        "onboarding:write",
        "documents:read",
        "documents:write",
        "enrollment:manage",
    },
    "admin": {
        "read",
        "worklist:write",
        "worklist:approve",
        "workflow:write",
        "staff:assign",
        "intervention:approve",
        "intervention:complete",
        "config:write",
        "audit:read",
        "demo:reset",
        "impact:run",
        "onboarding:write",
        "documents:read",
        "documents:write",
        "enrollment:manage",
    },
}


def staff_password_variable(username: str) -> str:
    return f"H3_STAFF_PASSWORD_{username.upper()}"


def authenticate_user(username: str, password: str) -> StaffAccount | None:
    account = STAFF_ACCOUNTS.get(username)
    if account is None or not password or len(password) < 16:
        return None
    configured = os.environ.get(staff_password_variable(account.username), "")
    if len(configured) >= 16 and hmac.compare_digest(password.encode(), configured.encode()):
        return account
    from h3_readmission.api.pg_credentials import get_database_url, verify_postgres_credential

    db_url = get_database_url()
    if db_url:
        pg_match = verify_postgres_credential(username, password, database_url=db_url)
        if pg_match is not None:
            return StaffAccount(pg_match[0], pg_match[1], pg_match[2])
    return None


def create_access_token(user: StaffAccount, ttl_seconds: int = 86400) -> str:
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
        expected = hmac.new(
            get_signing_secret().encode("utf-8"), b64.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Invalid signature")
        payload = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Token expired")
        return payload
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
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
