"""PostgreSQL (Neon) salted credential store and verifier for HC-03 staff accounts.

Passwords are never persisted in plaintext; each account stores an independent
random salt and a 200,000-iteration PBKDF2-HMAC-SHA256 digest. Offline execution
without H3_DATABASE_URL / DATABASE_URL falls back cleanly to process environment
variables in auth.py.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
from typing import Any

PBKDF2_ITERATIONS = 200_000
HASH_ALGORITHM = "pbkdf2_sha256_200000"


def get_database_url() -> str | None:
    url = (os.environ.get("H3_DATABASE_URL") or os.environ.get("DATABASE_URL") or "").strip()
    return url or None


def hash_password(password: str, salt: str | None = None) -> tuple[str, str]:
    """Return (salt, hex_digest) using PBKDF2-HMAC-SHA256."""
    use_salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        use_salt.encode("utf-8"),
        PBKDF2_ITERATIONS,
    ).hex()
    return use_salt, digest


def verify_password_hash(password: str, salt: str, expected_hash: str) -> bool:
    if not password or not salt or not expected_hash:
        return False
    _, computed = hash_password(password, salt=salt)
    return hmac.compare_digest(computed, expected_hash)


def _connect_pg(database_url: str) -> Any:
    import psycopg

    return psycopg.connect(database_url, connect_timeout=5)


def ensure_staff_credentials_schema(conn: Any) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS staff_credentials (
                username TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                role TEXT NOT NULL,
                permissions_json JSONB NOT NULL,
                password_salt TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                hash_algorithm TEXT NOT NULL DEFAULT 'pbkdf2_sha256_200000',
                is_active BOOLEAN NOT NULL DEFAULT TRUE,
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            """
        )
    conn.commit()


def sync_staff_credentials_to_postgres(
    *,
    database_url: str,
    passwords_by_user: dict[str, str],
    staff_accounts: dict[str, Any],
    role_permissions: dict[str, set[str]],
) -> list[dict[str, Any]]:
    """Create schema if needed and upsert salted PBKDF2 hashes for all staff accounts."""
    synced: list[dict[str, Any]] = []
    with _connect_pg(database_url) as conn:
        ensure_staff_credentials_schema(conn)
        with conn.cursor() as cur:
            for username, acct in staff_accounts.items():
                pwd = passwords_by_user.get(username, "")
                if len(pwd) < 16:
                    raise ValueError(f"Password for '{username}' must be at least 16 characters.")
                salt, digest = hash_password(pwd)
                perms = sorted(role_permissions.get(acct.role, {"read"}))
                cur.execute(
                    """
                    INSERT INTO staff_credentials(
                        username, display_name, role, permissions_json,
                        password_salt, password_hash, hash_algorithm, is_active, updated_at
                    ) VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s, TRUE, NOW())
                    ON CONFLICT (username) DO UPDATE SET
                        display_name = EXCLUDED.display_name,
                        role = EXCLUDED.role,
                        permissions_json = EXCLUDED.permissions_json,
                        password_salt = EXCLUDED.password_salt,
                        password_hash = EXCLUDED.password_hash,
                        hash_algorithm = EXCLUDED.hash_algorithm,
                        is_active = TRUE,
                        updated_at = NOW();
                    """,
                    (username, acct.display_name, acct.role, json.dumps(perms), salt, digest, HASH_ALGORITHM),
                )
                synced.append({"username": username, "role": acct.role, "permissions": perms, "status": "synced"})
        conn.commit()
    return synced


def verify_postgres_credential(
    username: str,
    password: str,
    *,
    database_url: str | None = None,
) -> tuple[str, str, str] | None:
    """Verify staff password against PostgreSQL staff_credentials if database_url is set."""
    url = (database_url or get_database_url() or "").strip()
    if not url or not password:
        return None
    try:
        with _connect_pg(url) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT username, display_name, role, password_salt, password_hash, is_active
                    FROM staff_credentials
                    WHERE username = %s
                    """,
                    (username,),
                )
                row = cur.fetchone()
        if not row or not bool(row[5]):
            return None
        if verify_password_hash(password, str(row[3]), str(row[4])):
            return str(row[0]), str(row[1]), str(row[2])
        return None
    except Exception:
        return None
