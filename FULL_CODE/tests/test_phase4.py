"""Backend integration tests for ZENITH'26 HC-03 FastAPI v1 application."""

from __future__ import annotations

import io
import os

import pandas as pd
from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.config import get_paths

PATHS = get_paths()


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_end_to_end_20_step_workflow_and_restart_persistence(tmp_path):
    db_path = tmp_path / "e2e_app.db"
    app1 = create_app(db_path=db_path)

    with TestClient(app1) as client:
        # 1-2. Health & Auth
        h = client.get("/api/v1/health")
        assert h.status_code == 200 and h.json()["ready"] is True
        assert h.json()["indexed_encounters"] == 5486

        # Unauthenticated rejected
        assert client.get("/api/v1/dashboard").status_code == 401

        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        hdr_rev = _login(client, "reviewer", os.environ["H3_STAFF_PASSWORD_REVIEWER"])
        hdr_admin = _login(client, "admin", os.environ["H3_STAFF_PASSWORD_ADMIN"])

        # RBAC: coordinator cannot update config or reset demo
        assert client.post("/api/v1/config/update", headers=hdr_coord, json={"default_weekly_capacity": 40}).status_code == 403
        assert client.post("/api/v1/demo/reset", headers=hdr_coord, json={"confirm": True, "confirmation_phrase": "RESET_DEMO_WORKFLOW"}).status_code == 403

        # 3. Dashboard stats
        dash = client.get("/api/v1/dashboard?week=2025-11-24", headers=hdr_coord)
        assert dash.status_code == 200
        assert dash.json()["total_discharge_encounters"] == 5486
        assert dash.json()["weekly_outreach_capacity"] == 50

        # 4. Browse & search patients
        pts = client.get("/api/v1/patients?week=2025-11-24&page=1&page_size=10&sort_desc=true", headers=hdr_coord)
        assert pts.status_code == 200
        assert len(pts.json()["items"]) == 10
        top_eid = pts.json()["items"][0]["encounter_id"]

        # 5-6. Prediction & explanation
        det = client.get(f"/api/v1/patients/{top_eid}", headers=hdr_coord)
        assert det.status_code == 200
        exp = client.get(f"/api/v1/patients/{top_eid}/explanation", headers=hdr_coord)
        assert exp.status_code == 200
        assert "raw uncalibrated CatBoost log-odds space" in exp.json()["explanations"]["model_associated_risk_contributors"]["space_note"]

        # Single prediction endpoint
        r_single = client.post("/api/v1/predictions/single", headers=hdr_coord, json={
            "admit_date": "2025-11-20", "discharge_date": "2025-11-24", "age": 72, "sex": "M",
            "payer_type": "PM-JAY (Ayushman Bharat)", "admission_type": "Emergency",
            "department": "General Medicine", "primary_dx_code": "I50.0",
            "n_secondary_dx": 1, "length_of_stay_days": 4, "prior_admissions_6m": 2,
            "prior_admissions_12m": 3, "prior_ed_visits_12m": 1, "discharge_disposition": "Home",
            "n_discharge_medications": 9, "followup_scheduled": "N",
        })
        assert r_single.status_code == 200
        assert "cannot apply batch-level HIGH-confidence duplicate harmonization" in r_single.json()["duplicate_context_disclosure"]

        # 7. Generate 50-patient operational worklist & approve
        wl = client.post("/api/v1/worklists/generate", headers=hdr_coord, json={"discharge_week_start": "2025-11-24", "capacity": 50})
        assert wl.status_code == 200
        wl_id = wl.json()["worklist_id"]
        assert len(wl.json()["selected"]) == 50
        assert client.post(f"/api/v1/worklists/{wl_id}/approve", headers=hdr_rev, json={"note": "Approved"}).status_code == 200

        # 8-12. Review, approve, assign, and record simulated contact on an intervention
        ivs = client.get("/api/v1/interventions?week=2025-11-24&status=pending_review", headers=hdr_coord).json()["items"]
        nurse_iv = next(x for x in ivs if x["responsible_role"] == "nurse")
        rec_id = nurse_iv["recommendation_id"]

        assert client.post(f"/api/v1/interventions/{rec_id}/action", headers=hdr_rev, json={"action": "approve", "note": "Clinically appropriate"}).status_code == 200
        assert client.post(f"/api/v1/interventions/{rec_id}/action", headers=hdr_coord, json={"action": "assign", "assigned_staff": "Nurse-1"}).status_code == 200
        assert client.post(f"/api/v1/interventions/{rec_id}/action", headers=hdr_coord, json={"action": "contact_attempted", "note": "Called 1st attempt"}).status_code == 200

        # Invalid transition rejected
        assert client.post(f"/api/v1/interventions/{rec_id}/action", headers=hdr_rev, json={"action": "approve"}).status_code == 400

        # 13. Audit event & hash-chain verification
        aud = client.get(f"/api/v1/audit?target_id={rec_id}", headers=hdr_rev)
        assert aud.status_code == 200 and len(aud.json()["items"]) == 3
        ver = client.get("/api/v1/audit/verify", headers=hdr_rev)
        assert ver.status_code == 200 and ver.json()["chain_valid"] is True

        # 14. Export CSV & PDF
        assert client.get(f"/api/v1/exports/{wl_id}/csv", headers=hdr_coord).status_code == 200
        assert client.get(f"/api/v1/exports/{wl_id}/pdf", headers=hdr_coord).status_code == 200

        # 15-18. Capacity simulation, impact, fairness, model verification
        assert client.post("/api/v1/config/update", headers=hdr_admin, json={"default_weekly_capacity": 35, "preview_only": True}).status_code == 200
        imp = client.post("/api/v1/impact/simulate", headers=hdr_coord, json={"discharge_week_start": "2025-11-24", "capacity": 35, "scenario": "moderate"})
        assert imp.status_code == 200 and imp.json()["n_unique_patients_selected"] == 35
        fair = client.get("/api/v1/fairness", headers=hdr_coord)
        assert fair.status_code == 200 and "labeled_holdout_evaluation" in fair.json()
        mod_v = client.get("/api/v1/model/verify", headers=hdr_coord)
        assert mod_v.status_code == 200 and mod_v.json()["verification_gate"]["checksum_verified"] is True

    # 19. Restart backend on same DB and confirm persistence + warm start
    app2 = create_app(db_path=db_path)
    with TestClient(app2) as client2:
        h2 = client2.get("/api/v1/health").json()
        assert h2["warm_start"] is True
        hdr_coord2 = _login(client2, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        wl2 = client2.get(f"/api/v1/worklists/{wl_id}", headers=hdr_coord2)
        assert wl2.status_code == 200 and wl2.json()["status"] == "approved"


def test_pharmacist_unavailability_and_upload_validation(tmp_path):
    db_path = tmp_path / "pharm_test.db"
    app = create_app(db_path=db_path)
    with TestClient(app) as client:
        hdr_admin = _login(client, "admin", os.environ["H3_STAFF_PASSWORD_ADMIN"])
        # Make pharmacist unavailable
        r_cfg = client.post("/api/v1/config/update", headers=hdr_admin, json={"pharmacist_available": False, "reason": "Pharmacist on leave"})
        assert r_cfg.status_code == 200

        # Pharmacist task cannot be assigned to a nurse
        ivs = client.get("/api/v1/interventions?role=pharmacist&page_size=5", headers=hdr_admin).json()["items"]
        pid = ivs[0]["recommendation_id"]
        assert client.post(f"/api/v1/interventions/{pid}/action", headers=hdr_admin, json={"action": "approve"}).status_code == 200
        r_bad_assign = client.post(f"/api/v1/interventions/{pid}/action", headers=hdr_admin, json={"action": "assign", "assigned_staff": "Nurse-1"})
        assert r_bad_assign.status_code == 400

        # CSV upload prediction
        sample_df = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str, "patient_id": str}).head(5)
        buf = io.BytesIO(sample_df.to_csv(index=False).encode("utf-8"))
        r_up = client.post("/api/v1/predictions/upload", headers=hdr_admin, files={"file": ("test5.csv", buf, "text/csv")})
        assert r_up.status_code == 200 and r_up.json()["n_records"] == 5

        # Malformed CSV rejected
        r_bad = client.post("/api/v1/predictions/upload", headers=hdr_admin, files={"file": ("bad.csv", b"col1,col2\n1,2\n", "text/csv")})
        assert r_bad.status_code == 400
