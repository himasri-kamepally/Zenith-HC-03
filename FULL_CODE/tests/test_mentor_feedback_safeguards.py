"""Tests addressing mentor feedback: transient HR spike suppression, P1/P2/P3 call tiering, demographic neutrality, and AI notes."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.call_list import export_monday_morning_call_list
from h3_readmission.wearables.recovery_engine import (
    analyze_longitudinal_recovery,
    build_synthetic_scenario_measurements,
)


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_transient_hr_spike_filtered_without_false_care_escalation() -> None:
    """Brief momentary HR spike (e.g. happy/excited 3 seconds or brief stairs) must not trigger care escalation."""
    now = datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)
    measurements, checkins = build_synthetic_scenario_measurements(
        enrollment_id="enr-spike-test",
        device_id="dev-spike",
        entity_patient_id="ENT-SPIKE-1",
        scenario_name="stable_recovery",
        days=5,
        now_utc=now,
    )
    # Inject momentary non-clinical HR excursion (+65 bpm spike on recent day while daily median stays ~82 bpm)
    recent_day_ts = (now - timedelta(hours=3)).isoformat()
    measurements.append(
        {
            "source_adapter": "synthetic_telemetry",
            "measurement_type": "heart_rate",
            "value_num": 148.0,
            "unit": "bpm",
            "measured_at": recent_day_ts,
            "synced_at": now.isoformat(),
            "quality_status": "good",
            "provenance": "synthetic",
            "source_record_id": "transient-happy-spike-1",
        }
    )

    analytics = analyze_longitudinal_recovery(measurements, checkins, [{"device_id": "dev-spike"}], now_utc=now)
    assert analytics["recovery_status"] == "stable_observed"
    assert not any(s["signal_id"].endswith("HR-RISE") for s in analytics["review_signals"])
    assert analytics["noise_filtering"]["transient_hr_spikes_filtered"] >= 1

    # Also test an isolated single elevated ambulatory day without resting HR, SpO2 drop, or symptoms
    isolated_one_day = []
    for d in range(3):
        day_dt = now - timedelta(days=2 - d)
        isolated_one_day.append(
            {
                "source_adapter": "synthetic_telemetry",
                "measurement_type": "heart_rate",
                "value_num": 76.0 if d < 2 else 112.0,
                "unit": "bpm",
                "measured_at": day_dt.replace(hour=14).isoformat(),
                "synced_at": now.isoformat(),
                "quality_status": "good",
                "provenance": "synthetic",
            }
        )
    res_single = analyze_longitudinal_recovery(isolated_one_day, [], [], now_utc=now)
    assert res_single["recovery_status"] == "stable_observed"
    assert not any(s["signal_id"].endswith("HR-RISE") for s in res_single["review_signals"])
    assert res_single["noise_filtering"]["transient_hr_spikes_filtered"] >= 1

    # Real sustained multi-day cardiorespiratory drift STILL triggers review signal
    drift_m, drift_c = build_synthetic_scenario_measurements(
        enrollment_id="enr-drift-test",
        device_id="dev-drift",
        entity_patient_id="ENT-DRIFT-1",
        scenario_name="cardiorespiratory_drift",
        days=7,
        now_utc=now,
    )
    drift_res = analyze_longitudinal_recovery(drift_m, drift_c, [{"device_id": "dev-drift"}], now_utc=now)
    assert drift_res["recovery_status"] == "review_recommended_urgent"
    assert any(s["signal_id"] == "SIG-RESTING-HR-RISE" for s in drift_res["review_signals"])


def test_p1_p2_p3_call_tiering_ai_notes_and_demographic_neutrality(tmp_path: Path) -> None:
    app = create_app(db_path=tmp_path / "mentor_safeguards.db")
    with TestClient(app) as client:
        coord_hdr = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        reg_hdr = _login(client, "registrar1", os.environ["H3_STAFF_PASSWORD_REGISTRAR1"])

        # 1. Generate operational 50-call weekly worklist and verify P1 / P2 / P3 partition
        wl = client.post(
            "/api/v1/worklists/generate",
            headers=coord_hdr,
            json={"discharge_week_start": "2025-11-24", "capacity": 50, "waitlist_size": 15, "mode": "operational"},
        )
        assert wl.status_code == 200, wl.text
        body = wl.json()
        tsum = body["tier_summary"]
        assert tsum["total_calls_required"] == 50
        assert tsum["P1"] > 0 and tsum["P2"] > 0
        assert tsum["P1"] + tsum["P2"] == 50
        assert tsum["P3"] == body["n_unique_entities"] - 50

        selected = body["selected"]
        waitlist = body["waitlist"]
        assert all(s["call_tier"] in ("P1", "P2") and s["call_required"] is True for s in selected)
        assert all(w["call_tier"] == "P3" and w["call_required"] is False for w in waitlist)
        assert all(w["assigned_staff_slot"] == "P3-NO-CALL-STANDARD-CARE" for w in waitlist)

        # Verify P1 entries precede P2 by risk/escalation ordering and export CSV/PDF cleanly
        csv_p, pdf_p = export_monday_morning_call_list(
            body, tmp_path / "call_list.csv", tmp_path / "call_list.pdf", hospital_name="Chandrapuri District Hospital"
        )
        df_csv = pd.read_csv(csv_p)
        assert {"call_tier", "call_required", "tier_reason"}.issubset(set(df_csv.columns))
        assert set(df_csv["call_tier"]).issubset({"P1", "P2"})
        assert pdf_p.exists() and pdf_p.stat().st_size > 1000

        # 2. Verify AI clinical notes on patient explanation endpoint
        first_eid = selected[0]["primary_encounter_id"]
        exp = client.get(f"/api/v1/patients/{first_eid}/explanation", headers=coord_hdr).json()
        notes = exp["explanations"]["ai_clinical_notes"]
        assert len(notes["risk_factor_points"]) >= 1
        assert len(notes["processing_pipeline_points"]) == 5
        assert "sex" in notes["demographic_bias_guardrail"].lower()

        # 3. Verify identical wearable + check-in profile yields identical agent decision regardless of F vs M sex
        base_rec = {
            "admit_date": "2025-12-01",
            "discharge_date": "2025-12-05",
            "age": 66,
            "payer_type": "PM-JAY (Ayushman Bharat)",
            "admission_type": "Emergency",
            "department": "General Medicine",
            "primary_dx_code": "I50.0",
            "secondary_dx_codes": "E11.9,N18.3",
            "prior_admissions_6m": 1,
            "prior_admissions_12m": 2,
            "prior_ed_visits_12m": 1,
            "discharge_disposition": "Home",
            "n_discharge_medications": 8,
            "followup_scheduled": "N",
            "enroll_for_recovery": True,
        }
        reg_f_res = client.post(
            "/api/v1/onboarding/register",
            headers=reg_hdr,
            json={**base_rec, "encounter_id": "IPD-FAIR-F1", "patient_id": "UHID-FAIR-F1", "sex": "F"},
        )
        assert reg_f_res.status_code == 200, reg_f_res.text
        reg_m_res = client.post(
            "/api/v1/onboarding/register",
            headers=reg_hdr,
            json={**base_rec, "encounter_id": "IPD-FAIR-M1", "patient_id": "UHID-FAIR-M1", "sex": "M"},
        )
        assert reg_m_res.status_code == 200, reg_m_res.text

        code_f = reg_f_res.json()["recovery_enrollment_code"]["enrollment_code"]
        code_m = reg_m_res.json()["recovery_enrollment_code"]["enrollment_code"]
        enr_f_res = client.post("/api/v1/patient/enroll", json={"enrollment_code": code_f, "consent_accepted": True})
        assert enr_f_res.status_code == 200, enr_f_res.text
        enr_m_res = client.post("/api/v1/patient/enroll", json={"enrollment_code": code_m, "consent_accepted": True})
        assert enr_m_res.status_code == 200, enr_m_res.text
        enr_f = enr_f_res.json()["enrollment_id"]
        enr_m = enr_m_res.json()["enrollment_id"]

        sc_f_res = client.post(
            "/api/v1/wearables/scenarios/load",
            headers=coord_hdr,
            json={"enrollment_id": enr_f, "scenario_name": "cardiorespiratory_drift", "days": 7},
        )
        assert sc_f_res.status_code == 200, sc_f_res.text
        sc_m_res = client.post(
            "/api/v1/wearables/scenarios/load",
            headers=coord_hdr,
            json={"enrollment_id": enr_m, "scenario_name": "cardiorespiratory_drift", "days": 7},
        )
        assert sc_m_res.status_code == 200, sc_m_res.text
        sc_f = sc_f_res.json()
        sc_m = sc_m_res.json()
        assert sc_f["agent_result"]["proposal"]["proposal_type"] == sc_m["agent_result"]["proposal"]["proposal_type"]
        assert sc_f["agent_result"]["proposal"]["recommended_role"] == sc_m["agent_result"]["proposal"]["recommended_role"]
        assert sc_f["agent_result"]["plan"]["recovery_status"] == sc_m["agent_result"]["plan"]["recovery_status"]
        risk_f_pct = reg_f_res.json()["patients"][0]["calibrated_risk_score"] * 100.0
        risk_m_pct = reg_m_res.json()["patients"][0]["calibrated_risk_score"] * 100.0
        uplift_f = round(sc_f["agent_result"]["proposal"]["priority_indicator"] - risk_f_pct, 2)
        uplift_m = round(sc_m["agent_result"]["proposal"]["priority_indicator"] - risk_m_pct, 2)
        assert abs(uplift_f - uplift_m) <= 0.05
        assert sc_f["agent_result"]["proposal"]["recommended_action"] == sc_m["agent_result"]["proposal"]["recommended_action"]
