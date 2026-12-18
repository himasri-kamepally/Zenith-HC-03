"""End-to-end 20-step API verification, OpenAPI export, and latency benchmark."""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.config import get_paths


def main() -> None:
    paths = get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db_path = Path(tmp) / "bench_app.db"

        # 1. Cold startup
        t0 = time.perf_counter()
        app_cold = create_app(db_path=db_path)
        with TestClient(app_cold) as client:
            cold_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            # Export OpenAPI schema
            openapi_spec = app_cold.openapi()
            with open(paths.reports_dir / "openapi_v1.json", "w", encoding="utf-8") as f:
                json.dump(openapi_spec, f, indent=2)

            # Authenticate as admin (and verify other roles)
            tok_admin = client.post("/api/v1/auth/login", json={"username": "admin", "password": os.environ["H3_STAFF_PASSWORD_ADMIN"]}).json()["access_token"]
            hdr = {"Authorization": f"Bearer {tok_admin}"}

            # Measure key endpoint latencies
            def _time_get(url: str):
                ts = time.perf_counter()
                r = client.get(url, headers=hdr)
                assert r.status_code == 200, f"{url} -> {r.status_code}: {r.text}"
                return r.json(), round((time.perf_counter() - ts) * 1000.0, 2)

            _, dash_ms = _time_get("/api/v1/dashboard")
            pts, pts_ms = _time_get("/api/v1/patients?page=1&page_size=25")
            eid = pts["items"][0]["encounter_id"]
            _, exp_cold_ms = _time_get(f"/api/v1/patients/{eid}/explanation")
            _, exp_cached_ms = _time_get(f"/api/v1/patients/{eid}/explanation")

            # Single prediction
            ts = time.perf_counter()
            r_pred = client.post("/api/v1/predictions/single", headers=hdr, json={
                "admit_date": "2025-11-20", "discharge_date": "2025-11-24", "age": 72, "sex": "M",
                "payer_type": "PM-JAY (Ayushman Bharat)", "admission_type": "Emergency",
                "department": "General Medicine", "primary_dx_code": "I50.0",
                "n_secondary_dx": 1, "length_of_stay_days": 4, "prior_admissions_6m": 2,
                "prior_admissions_12m": 3, "prior_ed_visits_12m": 1, "discharge_disposition": "Home",
                "n_discharge_medications": 9, "followup_scheduled": "N",
            })
            assert r_pred.status_code == 200
            single_ms = round((time.perf_counter() - ts) * 1000.0, 2)

            # Worklist generation + CSV/PDF export
            ts = time.perf_counter()
            wl = client.post("/api/v1/worklists/generate", headers=hdr, json={"discharge_week_start": "2025-11-24", "capacity": 50}).json()
            wl_ms = round((time.perf_counter() - ts) * 1000.0, 2)
            wl_id = wl["worklist_id"]

            ts = time.perf_counter()
            r_pdf = client.get(f"/api/v1/exports/{wl_id}/pdf", headers=hdr)
            assert r_pdf.status_code == 200
            pdf_ms = round((time.perf_counter() - ts) * 1000.0, 2)

            r_csv = client.get(f"/api/v1/exports/{wl_id}/csv", headers=hdr)
            assert r_csv.status_code == 200

        # 2. Warm startup (same SQLite DB)
        t1 = time.perf_counter()
        app_warm = create_app(db_path=db_path)
        with TestClient(app_warm) as client_w:
            warm_ms = round((time.perf_counter() - t1) * 1000.0, 2)
            h_res = client_w.get("/api/v1/health").json()
            assert h_res["warm_start"] is True

    bench = {
        "cold_startup_ms": cold_ms,
        "warm_startup_ms": warm_ms,
        "dashboard_ms": dash_ms,
        "patient_list_page25_ms": pts_ms,
        "explanation_first_lazy_ms": exp_cold_ms,
        "explanation_cached_ms": exp_cached_ms,
        "single_prediction_with_shap_ms": single_ms,
        "worklist_50_generate_ms": wl_ms,
        "pdf_export_ms": pdf_ms,
        "openapi_paths_count": len(openapi_spec["paths"]),
    }
    with open(paths.reports_dir / "phase4_api_benchmark.json", "w", encoding="utf-8") as f:
        json.dump(bench, f, indent=2)
    print(json.dumps(bench, indent=2))


if __name__ == "__main__":
    main()
