"""Tests for cloud security hardening, readiness probes, rate limiting, and SQLite backup/restore."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.api.auth import get_signing_secret
from h3_readmission.cloud_backup import create_sqlite_snapshot, restore_sqlite_snapshot


@contextmanager
def _temp_env(overrides: dict[str, str | None]) -> Iterator[None]:
    previous = {k: os.environ.get(k) for k in overrides}
    try:
        for k, v in overrides.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        yield
    finally:
        for k, prev in previous.items():
            if prev is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = prev


def test_require_prod_secret_fails_closed() -> None:
    with (
        _temp_env({"H3_REQUIRE_PROD_SECRET": "1", "H3_AUTH_SECRET": "short"}),
        pytest.raises(RuntimeError, match="H3_AUTH_SECRET"),
    ):
        get_signing_secret()


def test_cloud_security_headers_cors_demo_disabled_and_ready(tmp_path: Path) -> None:
    db_path = tmp_path / "cloud_sec.db"
    with _temp_env(
        {
            "H3_LOCAL_DEMO_MODE": "0",
            "H3_REQUIRE_PROD_SECRET": "1",
            "H3_AUTH_SECRET": "zenith26-hc03-cloud-test-signing-key",
            "H3_CORS_ORIGINS": "https://lumera.example.org",
            "H3_RATE_LIMIT_ENABLED": "0",
        }
    ):
        app = create_app(db_path=db_path)
        with TestClient(app) as client:
            ready = client.get("/api/v1/health/ready", headers={"x-forwarded-proto": "https"})
            assert ready.status_code == 200
            body = ready.json()
            assert body["status"] == "ready"
            assert body["model_version"] == "h3_prod_v1.1.0"

            assert ready.headers["x-content-type-options"] == "nosniff"
            assert ready.headers["x-frame-options"] == "DENY"
            assert ready.headers["referrer-policy"] == "no-referrer"
            assert "no-store" in ready.headers["cache-control"]
            assert "max-age=31536000" in ready.headers["strict-transport-security"]

            # Local demo endpoint blocked when H3_LOCAL_DEMO_MODE=0
            demo_resp = client.post("/api/v1/auth/demo-login", json={"username": "admin"})
            assert demo_resp.status_code == 403

            # Empty password blocked on login
            empty_pw = client.post("/api/v1/auth/login", json={"username": "admin", "password": ""})
            assert empty_pw.status_code == 401

            # Localhost CORS rejected in non-demo mode; configured HTTPS origin allowed
            local_cors = client.options(
                "/api/v1/health/ready",
                headers={
                    "Origin": "http://127.0.0.1:5173",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert "access-control-allow-origin" not in local_cors.headers

            allowed_cors = client.options(
                "/api/v1/health/ready",
                headers={
                    "Origin": "https://lumera.example.org",
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert allowed_cors.headers.get("access-control-allow-origin") == "https://lumera.example.org"


def test_auth_rate_limiting_triggers_429(tmp_path: Path) -> None:
    db_path = tmp_path / "rate_limit.db"
    with _temp_env(
        {
            "H3_LOCAL_DEMO_MODE": "0",
            "H3_REQUIRE_PROD_SECRET": "1",
            "H3_AUTH_SECRET": "zenith26-hc03-rate-limit-signing-key",
            "H3_RATE_LIMIT_ENABLED": "1",
            "H3_AUTH_RATE_LIMIT_PER_MIN": "3",
            "H3_API_RATE_LIMIT_PER_MIN": "60",
        }
    ):
        app = create_app(db_path=db_path)
        with TestClient(app) as client:
            statuses = [
                client.post("/api/v1/auth/login", json={"username": "admin", "password": "wrong"}).status_code
                for _ in range(4)
            ]
            assert statuses[:3] == [401, 401, 401]
            assert statuses[3] == 429


def test_sqlite_snapshot_backup_and_restore_verification(tmp_path: Path) -> None:
    db_path = tmp_path / "source.db"
    with _temp_env(
        {
            "H3_LOCAL_DEMO_MODE": "0",
            "H3_REQUIRE_PROD_SECRET": "1",
            "H3_AUTH_SECRET": "zenith26-hc03-backup-test-signing-key",
            "H3_RATE_LIMIT_ENABLED": "0",
        }
    ):
        app = create_app(db_path=db_path)
        with TestClient(app) as client:
            assert client.get("/api/v1/health/ready").status_code == 200

        snap = create_sqlite_snapshot(db_path, tmp_path / "backups", compress=True)
        assert snap["integrity_check"] == "ok"
        assert snap["source_bytes"] > 0
        assert snap["size_bytes"] > 0
        snap_path = Path(snap["snapshot_path"])
        assert snap_path.exists()

        with pytest.raises(ValueError, match="SHA-256"):
            restore_sqlite_snapshot(snap_path, tmp_path / "bad.db", expected_sha256="0" * 64)

        restored = restore_sqlite_snapshot(
            snap_path,
            tmp_path / "restored.db",
            expected_sha256=snap["sha256"],
        )
        assert restored["integrity_check"] == "ok"
        assert restored["encounters_count"] > 0


def test_staff_security_with_legacy_demo_switch_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("H3_LOCAL_DEMO_MODE", "1")
    monkeypatch.delenv("H3_STAFF_PASSWORD_ADMIN")
    client = TestClient(create_app(db_path=tmp_path / "auth.db"))
    assert client.post("/api/v1/auth/demo-login", json={"username": "admin"}).status_code == 403
    login = client.post("/api/v1/auth/login", json={"username": "admin", "password": "unconfigured"})
    assert login.status_code == 401


@pytest.mark.parametrize("origin", ["*", "https://trusted.example,*", "http://outside.example"])
def test_insecure_cors_configuration_is_rejected(tmp_path, monkeypatch, origin):
    monkeypatch.setenv("H3_CORS_ORIGINS", origin)
    with pytest.raises(ValueError, match="H3_CORS_ORIGINS"):
        create_app(db_path=tmp_path / "invalid-cors.db")
