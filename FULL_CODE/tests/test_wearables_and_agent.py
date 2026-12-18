"""Comprehensive tests for HC-03 wearable ingestion, recovery analytics, agent orchestration, and safety invariants."""

from __future__ import annotations

import hashlib
import os
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.config import get_paths
from h3_readmission.wearables.recovery_engine import (
    analyze_longitudinal_recovery,
    normalize_measurement,
)

PATHS = get_paths()


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_normalization_unit_conversion_missing_vs_zero_and_errors():
    # km -> m conversion
    d_norm = normalize_measurement({"measurement_type": "distance_m", "value_num": 1.25, "unit": "km", "quality_status": "good"})
    assert d_norm["is_valid"] is True
    assert d_norm["normalized_value"] == 1250.0
    assert d_norm["normalized_unit"] == "m"

    # Ratio -> % conversion for SpO2
    sp_norm = normalize_measurement({"measurement_type": "spo2", "value_num": 0.96, "unit": "ratio", "quality_status": "good"})
    assert sp_norm["is_valid"] is True and sp_norm["normalized_value"] == 96.0

    # Sensor error & out-of-bounds rejection
    bad_hr = normalize_measurement({"measurement_type": "heart_rate", "value_num": 310.0, "unit": "bpm", "quality_status": "good"})
    assert bad_hr["is_valid"] is False
    err_sp = normalize_measurement({"measurement_type": "spo2", "value_num": 98.0, "unit": "%", "quality_status": "sensor_error"})
    assert err_sp["is_valid"] is False

    # Missing steps vs actual zero steps
    now = datetime(2026, 12, 16, 12, 0, tzinfo=timezone.utc)
    zero_day = analyze_longitudinal_recovery(
        measurements=[{
            "source_adapter": "moyoung_ble",
            "measurement_type": "steps",
            "value_num": 0.0,
            "unit": "count",
            "measured_at": (now - timedelta(hours=2)).isoformat(),
            "synced_at": now.isoformat(),
            "quality_status": "good",
            "provenance": "hardware_test",
        }],
        checkins=[],
        devices=[],
        now_utc=now,
    )
    assert zero_day["daily_series"][0]["steps_observed"] is True
    assert zero_day["daily_series"][0]["steps_total"] == 0.0

    missing_day = analyze_longitudinal_recovery(
        measurements=[{
            "source_adapter": "moyoung_ble",
            "measurement_type": "heart_rate",
            "value_num": 72.0,
            "unit": "bpm",
            "measured_at": (now - timedelta(hours=2)).isoformat(),
            "synced_at": now.isoformat(),
            "quality_status": "good",
            "provenance": "hardware_test",
        }],
        checkins=[],
        devices=[],
        now_utc=now,
    )
    assert missing_day["daily_series"][0]["steps_observed"] is False
    assert missing_day["daily_series"][0]["steps_total"] is None
    assert "Quiet-window resting HR not separated" in " ".join(missing_day["missing_information"])


def test_enrollment_auth_isolation_dedup_and_provenance(tmp_path):
    db_path = tmp_path / "wearable_auth.db"
    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        pts = client.get("/api/v1/patients?week=2025-11-24&page=1&page_size=2", headers=hdr_coord).json()["items"]
        eid_1 = pts[0]["encounter_id"]

        # Generate time-limited code
        gen = client.post("/api/v1/wearables/enrollments/generate-code", headers=hdr_coord, json={"encounter_id": eid_1, "ttl_minutes": 30})
        assert gen.status_code == 200
        code = gen.json()["enrollment_code"]

        # Cannot enroll without consent
        bad_consent = client.post("/api/v1/patient/enroll", json={"enrollment_code": code, "consent_accepted": False})
        assert bad_consent.status_code == 400

        # Invalid arbitrary code rejected
        assert client.post("/api/v1/patient/enroll", json={"enrollment_code": "HC3-FAKE-0000", "consent_accepted": True}).status_code == 400

        # Valid enrollment succeeds and issues patient-scoped token
        enr = client.post("/api/v1/patient/enroll", json={"enrollment_code": code, "consent_accepted": True})
        assert enr.status_code == 200
        p_token = enr.json()["patient_token"]
        hdr_pat = {"Authorization": f"Bearer {p_token}"}

        # Reusing single-use enrollment code rejected
        assert client.post("/api/v1/patient/enroll", json={"enrollment_code": code, "consent_accepted": True}).status_code == 409

        # Patient token CANNOT access hospital staff endpoints
        assert client.get("/api/v1/dashboard", headers=hdr_pat).status_code == 403
        assert client.get("/api/v1/wearables/overview", headers=hdr_pat).status_code == 403

        # Register hardware_test device
        dev_res = client.post(
            "/api/v1/patient/devices",
            headers=hdr_pat,
            json={
                "adapter_type": "moyoung_ble",
                "device_name": "FB BSW052",
                "device_identifier": "AA:BB:CC:DD:EE:FF",
                "firmware_version": "MOY-OYX3-2.0.4",
                "capabilities": ["battery", "spo2_on_demand"],
                "provenance": "hardware_test",
                "battery_pct": 80,
            },
        )
        assert dev_res.status_code == 200
        dev_id = dev_res.json()["device_id"]

        # Reject mixing synthetic batch into hardware_test device
        mix_res = client.post(
            "/api/v1/patient/telemetry/batch",
            headers=hdr_pat,
            json={
                "device_id": dev_id,
                "source_adapter": "moyoung_ble",
                "provenance": "synthetic",
                "measurements": [{
                    "source_adapter": "moyoung_ble",
                    "measurement_type": "spo2",
                    "value_num": 98.0,
                    "unit": "%",
                    "measured_at": "2026-12-16T10:00:00Z",
                    "quality_status": "good",
                    "source_record_id": "hw-1",
                    "provenance": "synthetic",
                }],
            },
        )
        assert mix_res.status_code == 400

        # Deduplication on identical hardware_test batch
        batch_body = {
            "device_id": dev_id,
            "source_adapter": "moyoung_ble",
            "provenance": "hardware_test",
            "battery_pct": 79,
            "connection_state": "disconnected",
            "measurements": [{
                "source_adapter": "moyoung_ble",
                "measurement_type": "spo2",
                "value_num": 98.0,
                "unit": "%",
                "measured_at": "2026-12-16T10:00:00Z",
                "quality_status": "good",
                "source_record_id": "hw-spo2-1",
                "provenance": "hardware_test",
            }],
        }
        r1 = client.post("/api/v1/patient/telemetry/batch", headers=hdr_pat, json=batch_body)
        assert r1.status_code == 200 and r1.json()["records_inserted"] == 1
        # Hard isolation (Section 15): hardware_test telemetry never triggers clinical agent proposals
        assert r1.json()["agent_result"] is None
        assert r1.json()["diagnostic_isolation"] is not None
        q_hw = client.get("/api/v1/wearables/priority-queue?week=2025-11-24", headers=hdr_coord).json()
        assert q_hw["fairness_allocation_audit"]["wearable_enrolled_total"] == 0
        assert q_hw["fairness_allocation_audit"]["hardware_test_isolated_count"] >= 1
        r2 = client.post("/api/v1/patient/telemetry/batch", headers=hdr_pat, json=batch_body)
        assert r2.status_code == 200 and r2.json()["records_inserted"] == 0 and r2.json()["records_deduplicated"] == 1

        # Device revocation blocks subsequent ingestion
        rev = client.post(f"/api/v1/patient/devices/{dev_id}/revoke", headers=hdr_pat)
        assert rev.status_code == 200 and rev.json()["status"] == "revoked"
        r3 = client.post("/api/v1/patient/telemetry/batch", headers=hdr_pat, json=batch_body)
        assert r3.status_code == 409

        # Admin purge removes hardware_test devices & records before distributable export
        hdr_admin = _login(client, "admin", os.environ["H3_STAFF_PASSWORD_ADMIN"])
        prg = client.post("/api/v1/wearables/diagnostics/purge", headers=hdr_admin)
        assert prg.status_code == 200 and prg.json()["purged_measurements"] == 1 and prg.json()["purged_devices"] == 1


def test_two_synthetic_scenarios_agent_replanning_and_frozen_model(tmp_path):
    db_path = tmp_path / "agent_e2e.db"
    sub_before = hashlib.sha256(PATHS.submission_csv.read_bytes()).hexdigest()
    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        hdr_rev = _login(client, "reviewer", os.environ["H3_STAFF_PASSWORD_REVIEWER"])
        hdr_admin = _login(client, "admin", os.environ["H3_STAFF_PASSWORD_ADMIN"])

        # Find a synthetic encounter with >=8 meds (triggers pharmacist med rec) if available in 2025-11-24
        pts = client.get("/api/v1/patients?week=2025-11-24&page=1&page_size=50", headers=hdr_coord).json()["items"]
        target = next((p for p in pts if p["n_discharge_medications"] >= 8), pts[0])
        eid = target["encounter_id"]
        frozen_risk_before = target["calibrated_risk_score"]

        # Enroll synthetic demo patient
        code = client.post("/api/v1/wearables/enrollments/generate-code", headers=hdr_coord, json={"encounter_id": eid}).json()["enrollment_code"]
        enr = client.post("/api/v1/patient/enroll", json={"enrollment_code": code, "consent_accepted": True}).json()
        enr_id = enr["enrollment_id"]

        # Scenario A: Stable recovery
        res_a = client.post(
            "/api/v1/wearables/scenarios/load",
            headers=hdr_coord,
            json={"enrollment_id": enr_id, "scenario_name": "stable_recovery", "days": 7},
        )
        assert res_a.status_code == 200
        prop_a = res_a.json()["agent_result"]["proposal"]
        assert prop_a["proposal_type"] == "continue_standard_monitoring"

        # Scenario B: Cardiorespiratory drift on SAME patient -> different care action, identical frozen CatBoost risk!
        res_b = client.post(
            "/api/v1/wearables/scenarios/load",
            headers=hdr_coord,
            json={"enrollment_id": enr_id, "scenario_name": "cardiorespiratory_drift", "days": 7},
        )
        assert res_b.status_code == 200
        agent_b = res_b.json()["agent_result"]
        prop_b = agent_b["proposal"]
        assert prop_b["proposal_type"] != prop_a["proposal_type"]
        assert agent_b["status"] == "awaiting_approval"
        assert len(agent_b["tool_history"]) >= 11

        # Verify frozen CatBoost probability is completely unchanged
        det_after = client.get(f"/api/v1/patients/{eid}", headers=hdr_coord).json()
        assert det_after["model_predictions"]["calibrated_risk_score"] == frozen_risk_before

        # Duplicate event prevention
        ws = app.state.service.wearable_service
        dup_run = ws.orchestrator.run_for_event(enr_id, trigger_event_id=agent_b["trigger_event_id"])
        assert dup_run["deduplicated"] is True

        # Pharmacist becomes unavailable -> Agent replans automatically!
        cfg_res = client.post(
            "/api/v1/config/update",
            headers=hdr_admin,
            json={"pharmacist_available": False, "reason": "Pharmacist on medical leave"},
        )
        assert cfg_res.status_code == 200
        if target["n_discharge_medications"] >= 8:
            replanned = cfg_res.json()["agent_replanned"]
            assert len(replanned) >= 1
            assert "DEFERRED-PHARMACIST" in replanned[0]["new_recommended_action"]

        # Fetch latest pending proposal and approve via human checkpoint
        act = client.get("/api/v1/wearables/agent/activity", headers=hdr_coord).json()
        pending_props = [p for p in act["proposals"] if p["enrollment_id"] == enr_id and p["status"] == "pending_review"]
        assert len(pending_props) >= 1
        latest_prop_id = pending_props[0]["proposal_id"]

        # Coordinator lacks intervention:approve -> 403
        assert client.post(
            f"/api/v1/wearables/proposals/{latest_prop_id}/review",
            headers=hdr_coord,
            json={"decision": "approved", "note": "Unauthorized"},
        ).status_code == 403

        # Non-saturating indicator preserves monotonic risk differentiation (not clamped at 100)
        assert prop_b["priority_indicator"] > round(frozen_risk_before * 100.0, 2)

        # Generate an active capacity-constrained (45/50) operational worklist to test genuine apply_to_worklist sync
        wl_res = client.post(
            "/api/v1/worklists/generate",
            headers=hdr_coord,
            json={"discharge_week_start": "2025-11-24", "capacity": 50, "waitlist_size": 10, "mode": "operational"},
        )
        assert wl_res.status_code == 200
        wl_id = wl_res.json()["worklist_id"]

        # Clinical reviewer approves & syncs proposal into operational worklist + secondary interventions
        rev_res = client.post(
            f"/api/v1/wearables/proposals/{latest_prop_id}/review",
            headers=hdr_rev,
            json={"decision": "approved", "note": "Approved nurse recovery escalation", "apply_to_worklist": True},
        )
        assert rev_res.status_code == 200 and rev_res.json()["status"] == "approved"
        if rev_res.json()["recommended_role"] != "pharmacist_deferred":
            assert rev_res.json()["applied_to_worklist_id"] == wl_id
            wl_after = client.get(f"/api/v1/worklists/{wl_id}", headers=hdr_coord).json()
            assert len(wl_after["selected"]) <= 50

        # Check recovery operational queue & fairness audit & official submission integrity
        q = client.get("/api/v1/wearables/priority-queue?week=2025-11-24", headers=hdr_coord).json()
        assert q["fairness_allocation_audit"]["weekly_capacity"] == 50
        audit_ok = client.get("/api/v1/audit/verify", headers=hdr_rev).json()
        assert audit_ok["chain_valid"] is True

    sub_after = hashlib.sha256(PATHS.submission_csv.read_bytes()).hexdigest()
    assert sub_before == sub_after


def test_agent_bounded_retry_failure_recovery_and_capacity_limit(tmp_path):
    db_path = tmp_path / "agent_retry_cap.db"
    app = create_app(db_path=db_path)

    with TestClient(app) as client:
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        hdr_rev = _login(client, "reviewer", os.environ["H3_STAFF_PASSWORD_REVIEWER"])

        # Generate and approve an official 50-patient operational worklist first
        wl = client.post(
            "/api/v1/worklists/generate",
            headers=hdr_coord,
            json={"discharge_week_start": "2025-11-24", "capacity": 50, "waitlist_size": 10, "mode": "operational"},
        ).json()
        assert client.post(f"/api/v1/worklists/{wl['worklist_id']}/approve", headers=hdr_rev, json={"note": "Approved"}).status_code == 200
        selected_ids = {x["entity_patient_id"] for x in wl["selected"]}

        # Find a patient NOT on the approved 50-patient worklist
        pts = client.get("/api/v1/patients?week=2025-11-24&page=1&page_size=100", headers=hdr_coord).json()["items"]
        outside = next(p for p in pts if p["entity_patient_id"] not in selected_ids)

        code = client.post("/api/v1/wearables/enrollments/generate-code", headers=hdr_coord, json={"encounter_id": outside["encounter_id"]}).json()["enrollment_code"]
        enr_id = client.post("/api/v1/patient/enroll", json={"enrollment_code": code, "consent_accepted": True}).json()["enrollment_id"]

        res = client.post(
            "/api/v1/wearables/scenarios/load",
            headers=hdr_coord,
            json={"enrollment_id": enr_id, "scenario_name": "cardiorespiratory_drift", "days": 7},
        )
        assert res.status_code == 200
        prop = res.json()["agent_result"]["proposal"]
        # Weekly 50-patient capacity is full -> must NOT silently displace approved worklist patients
        assert prop["proposal_type"] == "capacity_constrained_waitlist_escalation"
        assert prop["capacity_impact"]["displaces_approved_patient"] is False
        assert prop["capacity_impact"]["remaining_slots_before"] == 0

        # Cannot approve apply_to_worklist=True when capacity is exhausted
        conflict = client.post(
            f"/api/v1/wearables/proposals/{prop['proposal_id']}/review",
            headers=hdr_rev,
            json={"decision": "approved", "note": "Try overflow", "apply_to_worklist": True},
        )
        assert conflict.status_code == 409

        # Test bounded tool failure recovery (persisted 'failed' task on unrecoverable error)
        ws = app.state.service.wearable_service
        orig_fn = ws.orchestrator.tool_get_patient_discharge_context

        def failing_ctx(_eid: str):
            raise RuntimeError("Simulated transient DB failure")

        ws.orchestrator.tool_get_patient_discharge_context = failing_ctx
        try:
            ws.orchestrator.run_for_event(enr_id, trigger_event_id="evt-fail-test", max_retries=1)
            raise AssertionError("Expected RuntimeError")
        except RuntimeError:
            pass
        finally:
            ws.orchestrator.tool_get_patient_discharge_context = orig_fn

        act = client.get("/api/v1/wearables/agent/activity", headers=hdr_coord).json()
        failed_task = next(t for t in act["tasks"] if t["trigger_event_id"] == "evt-fail-test")
        assert failed_task["status"] == "failed"
        assert "Simulated transient DB failure" in failed_task["error_message"]
        # 1 initial + 1 retry = 2 attempts recorded in tool_history
        assert len(failed_task["tool_history"]) == 2


def test_core_hc03_resilient_when_wearables_disabled_and_out_of_scope_rejected(tmp_path, monkeypatch):
    monkeypatch.setenv("H3_ENABLE_WEARABLES", "0")
    disabled_app = create_app(db_path=tmp_path / "core_only.db")
    with TestClient(disabled_app) as client:
        assert client.get("/api/v1/health").status_code == 200
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        wl = client.post(
            "/api/v1/worklists/generate",
            headers=hdr_coord,
            json={"discharge_week_start": "2025-11-24", "capacity": 50, "waitlist_size": 10, "mode": "operational"},
        )
        assert wl.status_code == 200 and len(wl.json()["selected"]) == 50
        # Wearable routes are cleanly absent without harming core HC-03
        assert client.get("/api/v1/wearables/overview", headers=hdr_coord).status_code == 404

    monkeypatch.setenv("H3_ENABLE_WEARABLES", "1")
    enabled_app = create_app(db_path=tmp_path / "scope_check.db")
    with TestClient(enabled_app) as client:
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        pts = client.get("/api/v1/patients?week=2025-11-24&page=1&page_size=5", headers=hdr_coord).json()["items"]
        code = client.post("/api/v1/wearables/enrollments/generate-code", headers=hdr_coord, json={"encounter_id": pts[0]["encounter_id"]}).json()["enrollment_code"]
        enr = client.post("/api/v1/patient/enroll", json={"enrollment_code": code, "consent_accepted": True}).json()
        tok = enr["patient_token"]
        dev_id = client.post(
            "/api/v1/patient/devices",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "adapter_type": "moyoung_ble",
                "device_name": "Scope Watch",
                "device_identifier": "AA:BB:CC:DD:EE:01",
                "provenance": "hardware_test",
                "capabilities": ["battery", "steps"],
            },
        ).json()["device_id"]

        # Out-of-scope general-fitness calories / unverified sleep stages must be rejected
        for bad_type in ("calories_kcal", "sleep_stage"):
            bad = client.post(
                "/api/v1/patient/telemetry/batch",
                headers={"Authorization": f"Bearer {tok}"},
                json={
                    "device_id": dev_id,
                    "source_adapter": "moyoung_ble",
                    "provenance": "hardware_test",
                    "measurements": [{
                        "source_adapter": "moyoung_ble",
                        "measurement_type": bad_type,
                        "value_num": 100,
                        "unit": "unit",
                        "measured_at": "2026-12-16T10:00:00Z",
                        "source_record_id": f"bad-{bad_type}",
                        "provenance": "hardware_test",
                    }],
                },
            )
            assert bad.status_code == 422

        # Patient check-in + callback request + grounded patient portal reports
        chk = client.post(
            "/api/v1/patient/checkins",
            headers={"Authorization": f"Bearer {tok}"},
            json={
                "feeling_score": 3,
                "symptoms": ["Fatigue"],
                "medication_taken": True,
                "callback_requested": True,
                "callback_reason": "Need nurse clarification on medication timing",
            },
        )
        assert chk.status_code == 200 and chk.json()["checkin_id"].startswith("chk-")
        assert chk.json()["agent_result"] is not None
        dash = client.get("/api/v1/patient/dashboard", headers={"Authorization": f"Bearer {tok}"})
        assert dash.status_code == 200
        djson = dash.json()
        assert djson["daily_report"] is not None and djson["weekly_report"] is not None
        assert "care_reminders" in djson



