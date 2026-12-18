"""Regression and integration tests for Hospital Data Onboarding, Complete Journey, Hardware Diagnostics, and AWS Config."""

from __future__ import annotations

import json
import os
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.api.service import H3ApplicationService
from h3_readmission.engine import sha256_file
from h3_readmission.onboarding import generate_onboarding_template_xlsx


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_individual_registration_persistence_restart_and_patient_journey(tmp_path):
    db_file = tmp_path / "onb_single.db"
    app = create_app(db_path=db_file)
    with TestClient(app) as client:
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        hdr_nurse = _login(client, "nurse1", os.environ["H3_STAFF_PASSWORD_NURSE1"])

        # Nurse lacks onboarding:write
        denied = client.post(
            "/api/v1/onboarding/register",
            headers=hdr_nurse,
            json={
                "admit_date": "2025-12-08",
                "discharge_date": "2025-12-12",
                "age": 68,
                "sex": "M",
                "department": "General Medicine",
                "primary_dx_code": "I50.0",
                "discharge_disposition": "Home",
            },
        )
        assert denied.status_code == 403

        # Coordinator submits guided form omitting LOS, secondary count, and optional labs
        payload = {
            "encounter_id": "IPD-NEW-2025-001",
            "patient_id": "UHID-NEW-001",
            "admit_date": "2025-12-08",
            "discharge_date": "2025-12-13",
            "age": 71,
            "sex": "M",
            "payer_type": "PM-JAY (Ayushman Bharat)",
            "admission_type": "Emergency",
            "department": "General Medicine",
            "primary_dx_code": "I50.0",
            "secondary_dx_codes": "E11.9,N18.3,I10",
            "prior_admissions_6m": 2,
            "prior_ed_visits_12m": 3,
            "discharge_disposition": "Home",
            "n_discharge_medications": 10,
            "followup_scheduled": "N",
            "hb_g_dl": 9.8,
            "creatinine_mg_dl": 1.85,
            "albumin_g_dl": None,
            "enroll_for_recovery": True,
        }
        reg = client.post("/api/v1/onboarding/register", headers=hdr_coord, json=payload)
        assert reg.status_code == 200, reg.text
        data = reg.json()
        assert data["source_pathway"] == "individual_registration"
        assert data["model_version"] == "h3_prod_v1.1.0"
        assert data["derived_fields_applied"]["length_of_stay_days"] == 5
        assert data["derived_fields_applied"]["n_secondary_dx"] == 3
        assert data["derived_fields_applied"]["prior_admissions_12m"] == 2
        assert "2025-12-08" in data["weeks_touched"]
        assert "recovery_enrollment_code" in data

        pat = data["patients"][0]
        # Verify prediction matches standalone engine inference identically
        standalone = client.post(
            "/api/v1/predictions/single",
            headers=hdr_coord,
            json={
                "encounter_id": "IPD-NEW-2025-001",
                "patient_id": "UHID-NEW-001",
                "admit_date": "2025-12-08",
                "discharge_date": "2025-12-13",
                "age": 71,
                "sex": "M",
                "payer_type": "PM-JAY (Ayushman Bharat)",
                "admission_type": "Emergency",
                "department": "General Medicine",
                "primary_dx_code": "I50.0",
                "secondary_dx_codes": "E11.9,N18.3,I10",
                "n_secondary_dx": 3,
                "length_of_stay_days": 5,
                "prior_admissions_6m": 2,
                "prior_admissions_12m": 2,
                "prior_ed_visits_12m": 3,
                "discharge_disposition": "Home",
                "n_discharge_medications": 10,
                "followup_scheduled": "N",
                "hb_g_dl": 9.8,
                "creatinine_mg_dl": 1.85,
                "albumin_g_dl": None,
            },
        )
        assert standalone.status_code == 200
        assert abs(pat["calibrated_risk_score"] - standalone.json()["risk_score"]) < 1e-6

        # Week list & worklist generation immediately reflect new future discharge week
        wks = [w["week"] for w in client.get("/api/v1/weeks", headers=hdr_coord).json()["weeks"]]
        assert "2025-12-08" in wks
        wl = client.post(
            "/api/v1/worklists/generate",
            headers=hdr_coord,
            json={"discharge_week_start": "2025-12-08", "capacity": 50, "mode": "operational"},
        )
        assert wl.status_code == 200
        assert wl.json()["selected"][0]["primary_encounter_id"] == "IPD-NEW-2025-001"

        # Check 8-step Care Journey & audit trail
        detail = client.get("/api/v1/patients/IPD-NEW-2025-001", headers=hdr_coord)
        assert detail.status_code == 200
        dj = detail.json()
        assert len(dj["care_journey_steps"]) == 8
        assert dj["source_pathway"] == "individual_registration"
        assert dj["prediction_timestamp"] is not None
        assert "sodium_mmol_l not ordered/missing" in dj["explanations"]["missing_or_uncertain_information"]
        assert any(a["action"] == "PATIENTS_ONBOARDED" for a in dj["activity_history"])

        # Explanation works cleanly for newly registered encounter
        exp = client.get("/api/v1/patients/IPD-NEW-2025-001/explanation", headers=hdr_coord)
        assert exp.status_code == 200
        assert len(exp.json()["explanations"]["model_associated_risk_contributors"]["risk_increasing"]) > 0

    # Simulate backend restart on same SQLite DB: new patient must survive warm_start=True
    svc2 = H3ApplicationService(db_path=db_file)
    stats2 = svc2.initialize()
    assert stats2["warm_start"] is True
    assert stats2["indexed_encounters"] == 5487
    assert svc2.get_patient_detail("IPD-NEW-2025-001")["encounter_id"] == "IPD-NEW-2025-001"


def test_bulk_csv_excel_column_mapping_formatting_and_his_api(tmp_path):
    app = create_app(db_path=tmp_path / "onb_bulk.db")
    with TestClient(app) as client:
        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])

        # 1. Sample templates (CSV and valid OOXML XLSX)
        t_csv = client.get("/api/v1/onboarding/template.csv", headers=hdr_coord)
        assert t_csv.status_code == 200
        assert b"encounter_id,patient_id,admit_date" in t_csv.content

        t_xlsx = client.get("/api/v1/onboarding/template.xlsx", headers=hdr_coord)
        assert t_xlsx.status_code == 200
        with zipfile.ZipFile(Path(tmp_path / "tpl.xlsx").write_bytes(t_xlsx.content) and (tmp_path / "tpl.xlsx"), "r") as zf:
            assert any("sheet" in n for n in zf.namelist())

        # Commit Excel template workbook directly (rewriting IDs so unique)
        raw_xlsx = generate_onboarding_template_xlsx()
        prev_xlsx = client.post(
            "/api/v1/onboarding/preview",
            headers=hdr_coord,
            files={"file": ("sample.xlsx", raw_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert prev_xlsx.status_code == 200, prev_xlsx.text
        assert prev_xlsx.json()["valid_count"] == 2
        assert prev_xlsx.json()["invalid_count"] == 0

        com_xlsx = client.post(
            "/api/v1/onboarding/commit",
            headers=hdr_coord,
            files={"file": ("sample.xlsx", raw_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"skip_invalid": "true"},
        )
        assert com_xlsx.status_code == 200, com_xlsx.text
        assert com_xlsx.json()["valid_rows"] == 2

        # 2. Messy CSV with non-standard headers, DD/MM/YYYY dates, umol/L Cr, and 1 invalid row
        messy_csv = "\n".join([
            "ipd_no,uhid,admit_dt,discharge_dt,age_years,gender,clinical_unit_custom,dx_code,disposition,meds_count,sr_creatinine,hemoglobin",
            "IPD-MESSY-01,UHID-M-01,10/12/2025,14/12/2025,65,Female,General Medicine,I50.0,Home,9,185,94",
            "IPD-MESSY-BAD,UHID-M-02,10/12/2025,12/12/2025,11,M,,I50.0,Home,3,1.0,12.0",
        ]).encode("utf-8")

        for endpoint in ("preview", "commit"):
            for invalid_map in ('["department"]', '{"clinical_unit_custom": 1}', '{'):
                invalid_response = client.post(
                    f"/api/v1/onboarding/{endpoint}",
                    headers=hdr_coord,
                    files={"file": ("his_export.csv", messy_csv, "text/csv")},
                    data={"column_mapping": invalid_map},
                )
                assert invalid_response.status_code == 400, invalid_response.text

        too_large = b"x" * (5 * 1024 * 1024 + 1)
        for endpoint in ("predictions/upload", "onboarding/preview", "onboarding/commit"):
            response = client.post(
                f"/api/v1/{endpoint}",
                headers=hdr_coord,
                files={"file": ("large.csv", too_large, "text/csv")},
            )
            assert response.status_code == 413, response.text

        custom_map = json.dumps({"clinical_unit_custom": "department"})
        prev_messy = client.post(
            "/api/v1/onboarding/preview",
            headers=hdr_coord,
            files={"file": ("his_export.csv", messy_csv, "text/csv")},
            data={"column_mapping": custom_map},
        )
        assert prev_messy.status_code == 200, prev_messy.text
        pm = prev_messy.json()
        assert pm["valid_count"] == 1
        assert pm["invalid_count"] == 1
        assert pm["cleaning_summary"]["creatinine_umol_converted"] == 1
        assert pm["cleaning_summary"]["hb_gl_converted"] == 1
        assert "IPD-MESSY-BAD" in pm["validation_error_report_csv"]

        com_messy = client.post(
            "/api/v1/onboarding/commit",
            headers=hdr_coord,
            files={"file": ("his_export.csv", messy_csv, "text/csv")},
            data={"column_mapping": custom_map, "skip_invalid": "true"},
        )
        assert com_messy.status_code == 200
        assert com_messy.json()["valid_rows"] == 1
        assert com_messy.json()["patients"][0]["encounter_id"] == "IPD-MESSY-01"

        # 3. Documented HIS/EHR REST API ingestion
        his = client.post(
            "/api/v1/integrations/discharges",
            headers=hdr_coord,
            json={
                "source_system": "chandrapuri_his_mock",
                "records": [
                    {
                        "encounter_id": "IPD-HIS-API-01",
                        "patient_id": "UHID-HIS-API-01",
                        "admit_date": "2025-12-15",
                        "discharge_date": "2025-12-19",
                        "age": 74,
                        "sex": "M",
                        "department": "Cardiology",
                        "primary_dx_code": "I21.9",
                        "discharge_disposition": "Home",
                        "n_discharge_medications": 11,
                    }
                ],
            },
        )
        assert his.status_code == 200, his.text
        assert his.json()["source_pathway"] == "hospital_api"
        assert len(client.get("/api/v1/onboarding/batches", headers=hdr_coord).json()["items"]) == 3


def test_hardware_diagnostics_isolation_freshness_and_aws_cloud_config(tmp_path, monkeypatch):
    # Verify official submission CSV integrity stays untouched across tests
    sub_csv = Path(__file__).resolve().parents[2] / "submission" / "H3_predictions.csv"
    sub_sha_before = sha256_file(sub_csv)

    custom_db = tmp_path / "aws_efs_like.db"
    monkeypatch.setenv("H3_DB_PATH", str(custom_db))
    monkeypatch.setenv("H3_CORS_ORIGINS", "https://hc03-cloud.example.org")
    monkeypatch.setenv("H3_LOCAL_DEMO_MODE", "0")

    app = create_app()
    assert app.state is not None
    with TestClient(app) as client:
        assert custom_db.exists()
        # CORS configured for cloud origin, demo login strictly blocked
        h = client.get("/api/v1/health", headers={"Origin": "https://hc03-cloud.example.org"})
        assert h.status_code == 200
        assert h.headers.get("access-control-allow-origin") == "https://hc03-cloud.example.org"
        assert h.json()["local_demo_mode_enabled"] is False
        assert client.post("/api/v1/auth/demo-login", json={"username": "admin", "password": ""}).status_code == 403

        hdr_coord = _login(client, "coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"])
        code_res = client.post(
            "/api/v1/wearables/enrollments/generate-code",
            headers=hdr_coord,
            json={"encounter_id": "IPD-6DJK3MO2", "ttl_minutes": 60},
        ).json()
        enroll = client.post(
            "/api/v1/patient/enroll",
            json={"enrollment_code": code_res["enrollment_code"], "consent_accepted": True},
        ).json()
        hdr_pat = {"Authorization": f"Bearer {enroll['patient_token']}"}
        dev = client.post(
            "/api/v1/patient/devices",
            headers=hdr_pat,
            json={
                "adapter_type": "moyoung_ble",
                "device_name": "Fire-Boltt FB BSW052",
                "device_identifier": "test-watch-01",
                "firmware_version": "MOY-OYX3-2.0.4",
                "capabilities": ["heart_rate_history", "spo2_history", "step_history", "battery_level"],
                "provenance": "hardware_test",
                "battery_pct": 82,
                "connection_state": "connected",
            },
        ).json()

        # Sync 1 (earlier historical batch)
        s1 = client.post(
            "/api/v1/patient/telemetry/batch",
            headers=hdr_pat,
            json={
                "device_id": dev["device_id"],
                "source_adapter": "moyoung_ble",
                "provenance": "hardware_test",
                "battery_pct": 82,
                "connection_state": "connected",
                "measurements": [
                    {"source_adapter": "moyoung_ble", "measurement_type": "heart_rate", "value_num": 74, "unit": "bpm", "measured_at": "2026-12-16T08:00:00Z", "source_record_id": "hr-1", "provenance": "hardware_test"},
                    {"source_adapter": "moyoung_ble", "measurement_type": "steps", "value_num": 2400, "unit": "count", "measured_at": "2026-12-16T08:00:00Z", "source_record_id": "st-1", "provenance": "hardware_test"},
                ],
            },
        )
        assert s1.status_code == 200, s1.text
        # Sync 2 (fresh batch)
        s2 = client.post(
            "/api/v1/patient/telemetry/batch",
            headers=hdr_pat,
            json={
                "device_id": dev["device_id"],
                "source_adapter": "moyoung_ble",
                "provenance": "hardware_test",
                "battery_pct": 80,
                "connection_state": "connected",
                "measurements": [
                    {"source_adapter": "moyoung_ble", "measurement_type": "heart_rate", "value_num": 78, "unit": "bpm", "measured_at": "2026-12-17T09:00:00Z", "source_record_id": "hr-2", "provenance": "hardware_test"},
                    {"source_adapter": "moyoung_ble", "measurement_type": "spo2", "value_num": 98, "unit": "%", "measured_at": "2026-12-17T09:05:00Z", "source_record_id": "sp-2", "provenance": "hardware_test"},
                ],
            },
        )
        assert s2.status_code == 200, s2.text

        diag = client.get("/api/v1/wearables/diagnostics", headers=hdr_coord)
        assert diag.status_code == 200
        dd = diag.json()
        assert dd["isolated_hardware_mode"] is True
        assert dd["excluded_from_clinical_queue"] is True
        assert dd["device_count"] == 1
        d0 = dd["devices"][0]
        assert d0["freshness"]["status"] == "fresh"
        assert d0["new_records_count"] == 2
        assert d0["historical_records_count"] == 2
        assert "live_continuous_hr_streaming" in d0["device"]["unverified_capabilities"]
        assert len(d0["sync_logs"]) == 2

        # Must remain excluded from synthetic clinical priority queue
        q = client.get("/api/v1/wearables/priority-queue?week=2025-11-24", headers=hdr_coord).json()
        assert q["fairness_allocation_audit"]["hardware_test_isolated_count"] >= 1
        assert sha256_file(sub_csv) == sub_sha_before
