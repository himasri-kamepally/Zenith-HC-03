"""Phase 6 Independent & Adversarial Audit across ML, Robustness, Prioritization, Fairness, Impact, and AppSec."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from h3_readmission.api.app import create_app
from h3_readmission.cds_config import load_cds_config
from h3_readmission.config import get_paths
from h3_readmission.engine import ProductionReadmissionEngine
from h3_readmission.impact_and_fairness import estimate_scenario_impact
from h3_readmission.patient_intelligence import build_patient_intelligence_batch
from h3_readmission.prioritization import build_operational_weekly_call_list


def run_audit() -> dict[str, Any]:
    paths = get_paths()
    cfg = load_cds_config()
    prod_dir = paths.project_root / "models" / "production"
    engine = ProductionReadmissionEngine.load(prod_dir, icd10_csv=paths.icd10_csv)
    raw_test = pd.read_csv(paths.test_csv, dtype={"encounter_id": str, "patient_id": str})

    # 1. Final Production Model Robustness Probe
    rob_cases: list[dict[str, Any]] = []
    base_row = raw_test.iloc[[0]].copy()

    def _probe(name: str, df_in: pd.DataFrame) -> None:
        try:
            out = engine.predict_batch(df_in)
            ok = bool(len(out) == len(df_in) and np.isfinite(out["risk_score"]).all() and out["risk_score"].between(0.0, 1.0).all())
            rob_cases.append({"case": name, "status": "OK" if ok else "INVALID_OUTPUT", "n": len(out), "warnings": out["data_quality_warnings"].tolist()[:1]})
        except Exception as exc:
            rob_cases.append({"case": name, "status": f"ERROR: {type(exc).__name__}: {exc}", "n": len(df_in)})

    _probe("empty_dataframe_0_rows", raw_test.iloc[0:0].copy())
    _probe("single_patient_row", base_row.copy())
    _probe("all_labs_missing", base_row.assign(hb_g_dl=np.nan, creatinine_mg_dl=np.nan, sodium_mmol_l=np.nan, potassium_mmol_l=np.nan, albumin_g_dl=np.nan, hba1c_pct=np.nan, wbc_10e9_l=np.nan))
    _probe("unseen_dept_and_dx", base_row.assign(department="TELE_WARD_99", primary_dx_code="ZZZ_UNKNOWN"))
    _probe("ambiguous_creatinine_27", base_row.assign(creatinine_mg_dl=27.0))
    _probe("extreme_numeric_hb999_age150", base_row.assign(hb_g_dl=999.0, age=150))
    _probe("negative_prior_admits", base_row.assign(prior_admissions_6m=-3))
    _probe("malformed_discharge_date", base_row.assign(discharge_date="not-a-date"))
    _probe("large_batch_5486_rows", raw_test)

    # 2. All 26 Test Weeks Prioritization Audit
    records, _, _ = build_patient_intelligence_batch(engine, raw_test, cfg=cfg, compute_shap=False)
    weeks = sorted({r.discharge_week_start for r in records})
    wk_audit = []
    for wk in weeks:
        cl = build_operational_weekly_call_list(records, wk, capacity=50, cfg=cfg)
        sel = cl["selected"]
        risks = [s["calibrated_risk_score"] for s in sel]
        ents = [s["entity_patient_id"] for s in sel]
        wk_audit.append({
            "week": wk,
            "n_encounters": cl["n_week_encounters"],
            "n_unique": cl["n_unique_entities"],
            "selected": len(sel),
            "unique_selected_entities": len(set(ents)),
            "monotonically_non_increasing_risk": all(risks[i] >= risks[i + 1] for i in range(len(risks) - 1)),
        })

    # Capacity edge cases
    cap_checks = {}
    for c_val in [0, 1, 25, 35, 50, 75, 500]:
        cl_c = build_operational_weekly_call_list(records, weeks[-1], capacity=c_val, cfg=cfg)
        cap_checks[str(c_val)] = len(cl_c["selected"])

    # 3. AppSec & RBAC Matrix
    rbac_matrix: list[dict[str, Any]] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        app = create_app(db_path=Path(tmp) / "sec_audit.db")
        with TestClient(app) as client:
            creds = {
                "care_coordinator": ("coordinator", os.environ["H3_STAFF_PASSWORD_COORDINATOR"]),
                "nurse": ("nurse1", os.environ["H3_STAFF_PASSWORD_NURSE1"]),
                "pharmacist": ("pharmacist1", os.environ["H3_STAFF_PASSWORD_PHARMACIST1"]),
                "clinical_reviewer": ("reviewer", os.environ["H3_STAFF_PASSWORD_REVIEWER"]),
                "admin": ("admin", os.environ["H3_STAFF_PASSWORD_ADMIN"]),
            }
            tokens = {
                role: client.post("/api/v1/auth/login", json={"username": u, "password": pw}).json()["access_token"]
                for role, (u, pw) in creds.items()
            }
            # Test unauthenticated & invalid token
            unauth_code = client.get("/api/v1/dashboard").status_code
            bad_tok_code = client.get("/api/v1/dashboard", headers={"Authorization": "Bearer tampered.token"}).status_code

            for role, tok in tokens.items():
                h = {"Authorization": f"Bearer {tok}"}
                rbac_matrix.append({
                    "role": role,
                    "dashboard_get": client.get("/api/v1/dashboard", headers=h).status_code,
                    "worklist_gen_post": client.post("/api/v1/worklists/generate", headers=h, json={"discharge_week_start": "2025-11-24", "capacity": 50}).status_code,
                    "config_update_post": client.post("/api/v1/config/update", headers=h, json={"default_weekly_capacity": 45, "preview_only": True}).status_code,
                    "audit_get": client.get("/api/v1/audit", headers=h).status_code,
                    "demo_reset_post": client.post("/api/v1/demo/reset", headers=h, json={"confirm": False, "confirmation_phrase": "NO"}).status_code,
                })

    # 4. Impact edge cases
    imp_zero_c = estimate_scenario_impact(np.array([0.5, 0.3]), 0.0, 0.2, "zero_contact")
    imp_zero_r = estimate_scenario_impact(np.array([0.5, 0.3]), 0.7, 0.0, "zero_rrr")
    imp_empty = estimate_scenario_impact(np.array([]), 0.7, 0.2, "empty")

    report = {
        "robustness_probes": rob_cases,
        "weekly_prioritization_26w": {
            "n_weeks": len(wk_audit),
            "all_weeks_monotonic_risk": all(w["monotonically_non_increasing_risk"] for w in wk_audit),
            "all_weeks_unique_selected": all(w["selected"] == w["unique_selected_entities"] <= 50 for w in wk_audit),
            "capacity_edge_cases": cap_checks,
        },
        "security_audit": {
            "unauthenticated_dashboard_status": unauth_code,
            "invalid_token_status": bad_tok_code,
            "rbac_matrix": rbac_matrix,
        },
        "impact_edge_cases": {
            "zero_contact_averted": imp_zero_c["estimated_readmissions_averted"],
            "zero_rrr_averted": imp_zero_r["estimated_readmissions_averted"],
            "empty_averted": imp_empty["estimated_readmissions_averted"],
        },
    }
    with open(paths.reports_dir / "phase6_independent_audit.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report


if __name__ == "__main__":
    r = run_audit()
    print("=== ROBUSTNESS PROBES ===")
    print(pd.DataFrame(r["robustness_probes"]).to_string(index=False))
    print("\n=== WEEKLY PRIORITIZATION ===")
    print(json.dumps(r["weekly_prioritization_26w"], indent=2))
    print("\n=== RBAC MATRIX ===")
    print(pd.DataFrame(r["security_audit"]["rbac_matrix"]).to_string(index=False))
