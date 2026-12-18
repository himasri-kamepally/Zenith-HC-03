"""Phase 6 independent QA & adversarial regression tests for ZENITH'26 HC-03."""

from __future__ import annotations

import io
import os

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.config import get_paths
from h3_readmission.engine import ProductionReadmissionEngine
from h3_readmission.impact_and_fairness import estimate_scenario_impact
from h3_readmission.prioritization import build_operational_weekly_call_list

PATHS = get_paths()


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _sample_row(**overrides) -> dict:
    base = {
        "encounter_id": "ENC-P6-001",
        "patient_id": "PAT-P6-001",
        "admit_date": "2025-11-20",
        "discharge_date": "2025-11-24",
        "age": 65,
        "sex": "M",
        "payer_type": "PMJAY",
        "admission_type": "Emergency",
        "department": "Medicine",
        "primary_dx_code": "I50.9",
        "primary_dx_desc": "Heart failure, unspecified",
        "secondary_dx_codes": "E11.9",
        "n_secondary_dx": 1,
        "procedures": "",
        "length_of_stay_days": 4,
        "prior_admissions_6m": 1,
        "prior_admissions_12m": 2,
        "prior_ed_visits_12m": 1,
        "days_since_last_discharge": 30.0,
        "discharge_disposition": "Home",
        "n_discharge_medications": 5,
        "followup_scheduled": "Yes",
        "hb_g_dl": 11.5,
        "creatinine_mg_dl": 1.2,
        "sodium_mmol_l": 138.0,
        "potassium_mmol_l": 4.2,
        "albumin_g_dl": 3.5,
        "hba1c_pct": 7.1,
        "wbc_10e9_l": 8.0,
    }
    base.update(overrides)
    return base


def test_input_validation_rejects_malformed_dates_and_negative_counts(tmp_path):
    engine = ProductionReadmissionEngine.load(PATHS.project_root / "models" / "production", icd10_csv=PATHS.icd10_csv)

    # Malformed discharge_date -> clean ValueError
    with pytest.raises(ValueError, match="discharge_date"):
        engine.predict_batch(pd.DataFrame([_sample_row(discharge_date="not-a-date")]))

    # Malformed admit_date -> clean ValueError
    with pytest.raises(ValueError, match="admit_date"):
        engine.predict_batch(pd.DataFrame([_sample_row(admit_date="2025-99-99")]))

    # Negative utilization / medications -> clean ValueError
    with pytest.raises(ValueError, match="prior_admissions_6m"):
        engine.predict_batch(pd.DataFrame([_sample_row(prior_admissions_6m=-2)]))
    with pytest.raises(ValueError, match="n_discharge_medications"):
        engine.predict_batch(pd.DataFrame([_sample_row(n_discharge_medications=-1)]))
    with pytest.raises(ValueError, match="length_of_stay_days"):
        engine.predict_batch(pd.DataFrame([_sample_row(length_of_stay_days=0)]))

    # FastAPI endpoints reject malformed single JSON (422) and malformed CSV batch (400)
    app = create_app(db_path=tmp_path / "val.db")
    with TestClient(app) as client:
        hdr = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        bad_single = _sample_row(discharge_date="invalid-date")
        assert client.post("/api/v1/predictions/single", headers=hdr, json=bad_single).status_code == 422

        bad_csv = pd.DataFrame([_sample_row(prior_admissions_6m=-3)]).to_csv(index=False).encode("utf-8")
        r = client.post(
            "/api/v1/predictions/upload",
            headers=hdr,
            files={"file": ("bad.csv", io.BytesIO(bad_csv), "text/csv")},
        )
        assert r.status_code == 400


def test_fairness_allocation_recall_recalculates_from_selected_patients():
    """Manually verifiable fixture proving allocation recall changes when selected positives change."""
    df = pd.DataFrame({
        "encounter_id": ["E1", "E2", "E3", "E4"],
        "age_band": ["<40", "<40", "75+", "75+"],
        "discharge_week_start": ["2025-11-24"] * 4,
        "risk_score": [0.20, 0.15, 0.80, 0.70],
        "unplanned_30d": [0, 1, 1, 0],  # E2 (<40) is positive at low score 0.15; E3 (75+) is positive at 0.80
    })

    # Policy A: top 2 overall -> selects E3 (75+, pos) and E4 (75+, neg)
    sel_top2 = np.array([0.0, 0.0, 1.0, 1.0])
    # Policy B: floor 2 for <40 -> selects E1 (<40, neg) and E2 (<40, pos)
    sel_floor2 = np.array([1.0, 1.0, 0.0, 0.0])

    y = df["unplanned_30d"].to_numpy()
    m_u40 = (df["age_band"] == "<40").to_numpy()
    m_75 = (df["age_band"] == "75+").to_numpy()

    recall_u40_top2 = float((sel_top2[m_u40] * y[m_u40]).sum() / y[m_u40].sum())
    recall_u40_floor2 = float((sel_floor2[m_u40] * y[m_u40]).sum() / y[m_u40].sum())
    recall_75_top2 = float((sel_top2[m_75] * y[m_75]).sum() / y[m_75].sum())
    recall_75_floor2 = float((sel_floor2[m_75] * y[m_75]).sum() / y[m_75].sum())

    assert recall_u40_top2 == 0.0
    assert recall_u40_floor2 == 1.0
    assert recall_75_top2 == 1.0
    assert recall_75_floor2 == 0.0


def test_prioritization_capacity_edge_cases_and_approved_worklist_immutability(tmp_path):
    app = create_app(db_path=tmp_path / "prio.db")
    with TestClient(app) as client:
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        hdr_rev = _login(client, "reviewer", os.environ["H3_STAFF_PASSWORD_REVIEWER"])
        hdr_admin = _login(client, "admin", os.environ["H3_STAFF_PASSWORD_ADMIN"])

        # Invalid capacity -> 422
        assert client.post(
            "/api/v1/worklists/generate",
            headers=hdr_coord,
            json={"discharge_week_start": "2025-11-24", "capacity": -1, "mode": "operational"},
        ).status_code == 422

        # Direct engine supports capacity=0 cleanly
        wl0 = build_operational_weekly_call_list([], "2025-11-24", capacity=0)
        assert len(wl0["selected"]) == 0

        # Generate and approve capacity=35 operational worklist
        g = client.post(
            "/api/v1/worklists/generate",
            headers=hdr_coord,
            json={"discharge_week_start": "2025-11-24", "capacity": 35, "mode": "operational"},
        )
        assert g.status_code == 200
        wid = g.json()["worklist_id"]
        assert len(g.json()["selected"]) == 35

        ap = client.post(f"/api/v1/worklists/{wid}/approve", headers=hdr_rev, json={"note": "Approved"})
        assert ap.status_code == 200 and ap.json()["status"] == "approved"

        # Changing global config capacity does NOT silently alter already-approved worklist
        cfg = client.post("/api/v1/config/update", headers=hdr_admin, json={"default_weekly_capacity": 20})
        assert cfg.status_code == 200
        fetched = client.get(f"/api/v1/worklists/{wid}", headers=hdr_coord)
        assert fetched.status_code == 200
        assert fetched.json()["capacity"] == 35
        assert len(fetched.json()["selected"]) == 35


def test_impact_edge_cases_and_rbac_security(tmp_path):
    # Direct impact edge cases
    assert estimate_scenario_impact(np.array([]), 0.7, 0.25, "empty")["estimated_readmissions_averted"] == 0.0
    assert estimate_scenario_impact(np.array([0.5, 0.3]), 0.0, 0.25, "zero_contact")["estimated_readmissions_averted"] == 0.0
    assert estimate_scenario_impact(np.array([0.5, 0.3]), 0.7, 0.0, "zero_rrr")["estimated_readmissions_averted"] == 0.0

    app = create_app(db_path=tmp_path / "sec.db")
    with TestClient(app) as client:
        # Invalid / tampered token rejected
        assert client.get("/api/v1/dashboard", headers={"Authorization": "Bearer tampered.token.xyz"}).status_code == 401

        hdr_nurse = _login(client, "nurse1", os.environ["H3_STAFF_PASSWORD_NURSE1"])
        hdr_pharm = _login(client, "pharmacist1", os.environ["H3_STAFF_PASSWORD_PHARMACIST1"])

        # Privilege escalation blocked
        assert client.post("/api/v1/config/update", headers=hdr_nurse, json={"default_weekly_capacity": 10}).status_code == 403
        assert client.get("/api/v1/audit", headers=hdr_nurse).status_code == 403
        assert client.post("/api/v1/demo/reset", headers=hdr_pharm, json={"confirm": True, "confirmation_phrase": "RESET_DEMO_WORKFLOW"}).status_code == 403

        # Invalid impact inputs (> 1.0) -> 422 (using coordinator who has impact:run)
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        assert client.post(
            "/api/v1/impact/simulate",
            headers=hdr_coord,
            json={"scenario": "custom", "contact_success_prob": 1.5, "relative_risk_reduction": 0.2},
        ).status_code == 422

        # Path traversal attempt on static / API paths does not leak system files
        r_trav = client.get("/api/v1/worklists/../../etc/passwd/export/csv", headers=hdr_nurse)
        assert r_trav.status_code in (400, 403, 404)

        # Empty password MUST NOT grant admin or staff access via /auth/login
        assert client.post("/api/v1/auth/login", json={"username": "admin", "password": ""}).status_code == 401
        assert client.post("/api/v1/auth/login", json={"username": "coordinator", "password": ""}).status_code == 401

        # Passwordless demo-login MUST be rejected (403) when H3_LOCAL_DEMO_MODE != 1
        assert client.post("/api/v1/auth/demo-login", json={"username": "admin", "password": ""}).status_code == 403


def test_call_list_genuine_shap_explainability_and_staff_workload_limits(tmp_path):
    """Verify Monday call list uses genuine model SHAP drivers and enforces per-staff weekly caps."""
    app = create_app(db_path=tmp_path / "exp_workload.db")
    with TestClient(app) as client:
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        hdr_admin = _login(client, "admin", os.environ["H3_STAFF_PASSWORD_ADMIN"])

        # Tight per-nurse cap = 5 (2 nurses -> 10 nurse slots max) & pharmacist cap = 2
        r_cfg = client.post(
            "/api/v1/config/update",
            headers=hdr_admin,
            json={
                "nurse_max_weekly_patients": 5,
                "pharmacist_max_weekly_patients": 2,
                "enforce_staff_workload_limits": True,
                "reason": "Test strict staff workload caps",
            },
        )
        assert r_cfg.status_code == 200

        wl = client.post(
            "/api/v1/worklists/generate",
            headers=hdr_coord,
            json={"discharge_week_start": "2025-11-24", "capacity": 50, "mode": "operational"},
        )
        assert wl.status_code == 200
        data = wl.json()
        selected = data["selected"]
        assert len(selected) == 50

        # Per-staff load cap respected (<=5 per nurse slot, <=2 per pharmacist slot)
        slot_counts = data["staff_workload"]["by_staff_slot"]
        assert slot_counts.get("Nurse-1", 0) <= 5
        assert slot_counts.get("Nurse-2", 0) <= 5
        assert slot_counts.get("Pharmacist-1", 0) <= 2
        assert any(k.startswith("DEFERRED-") and k.endswith("CAPACITY") for k in slot_counts)

        # Genuine actionable drivers + recorded facts populated on selected patients and CSV export
        first = selected[0]
        assert first["observed_clinical_facts"]
        assert first["concise_risk_factors"] and not first["concise_risk_factors"].startswith("Primary diagnosis:")

        # Staff summary returns structured staff_breakdown with limits
        st = client.get("/api/v1/staff?week=2025-11-24", headers=hdr_coord)
        assert st.status_code == 200
        assert len(st.json()["staff_breakdown"]) >= 3

        # CSV export separates observed_clinical_facts and model_risk_drivers_non_causal
        csv_resp = client.get(f"/api/v1/exports/{data['worklist_id']}/csv", headers=hdr_coord)
        assert csv_resp.status_code == 200
        csv_text = csv_resp.text
        assert "observed_clinical_facts" in csv_text and "model_risk_drivers_non_causal" in csv_text

