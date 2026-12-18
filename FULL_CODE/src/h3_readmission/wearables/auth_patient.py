"""Scoped patient authentication and enrollment code verification for HC-03."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Any

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from h3_readmission.api.auth import get_signing_secret

_PATIENT_BEARER = HTTPBearer(auto_error=False)


def hash_enrollment_code(code: str) -> str:
    """Return deterministic SHA-256 hash of a normalized enrollment code."""
    normalized = code.strip().upper().replace(" ", "")
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def generate_enrollment_code() -> str:
    """Generate a human-enterable time-limited enrollment code (e.g. HC3-A9K2-M4P7)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    p1 = "".join(secrets.choice(alphabet) for _ in range(4))
    p2 = "".join(secrets.choice(alphabet) for _ in range(4))
    return f"HC3-{p1}-{p2}"


def create_patient_token(
    enrollment_id: str,
    entity_patient_id: str,
    encounter_id: str,
    jti: str,
    ttl_seconds: int = 30 * 86400,
) -> str:
    """Create HMAC-SHA256 bearer token scoped strictly to one enrollment."""
    payload = {
        "sub": f"patient:{enrollment_id}",
        "role": "patient",
        "enrollment_id": enrollment_id,
        "entity_patient_id": entity_patient_id,
        "encounter_id": encounter_id,
        "jti": jti,
        "exp": int(time.time()) + ttl_seconds,
    }
    b64 = base64.urlsafe_b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8")).decode("ascii")
    sig = hmac.new(get_signing_secret().encode("utf-8"), b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{b64}.{sig}"


def verify_patient_token(token: str) -> dict[str, Any]:
    """Verify HMAC signature, expiry, and strict patient role."""
    try:
        b64, sig = token.split(".", 1)
        expected = hmac.new(get_signing_secret().encode("utf-8"), b64.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError("Invalid token signature")
        payload = json.loads(base64.urlsafe_b64decode(b64.encode("ascii")).decode("utf-8"))
        if payload.get("role") != "patient":
            raise ValueError("Token is not scoped for patient access")
        if int(payload.get("exp", 0)) < int(time.time()):
            raise ValueError("Patient token expired")
        if not payload.get("enrollment_id"):
            raise ValueError("Missing enrollment scope")
        return payload
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired patient token: {exc}",
        ) from exc


def get_current_patient(creds: HTTPAuthorizationCredentials | None = Depends(_PATIENT_BEARER)) -> dict[str, Any]:
    if creds is None or not creds.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Patient authentication required.")
    return verify_patient_token(creds.credentials)
