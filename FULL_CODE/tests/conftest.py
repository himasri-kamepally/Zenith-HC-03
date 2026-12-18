"""Isolated, generated staff credentials for API test clients."""

import secrets

import pytest


@pytest.fixture(autouse=True)
def staff_test_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    for account in ("REGISTRAR1", "COORDINATOR", "NURSE1", "PHARMACIST1", "REVIEWER", "ADMIN"):
        monkeypatch.setenv(f"H3_STAFF_PASSWORD_{account}", secrets.token_urlsafe(24))
