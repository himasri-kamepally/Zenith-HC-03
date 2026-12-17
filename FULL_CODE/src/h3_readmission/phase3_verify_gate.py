"""Phase 3 Production Verification Gate for calibrated production model."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.engine import ProductionReadmissionEngine, sha256_file
from h3_readmission.features import get_feature_columns
from h3_readmission.preprocessing import LAB_COLS


def run_production_verification_gate(paths: ProjectPaths | None = None) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    prod_dir = paths.project_root / "models" / "production"

    manifest = json.loads((prod_dir / "manifest.json").read_text(encoding="utf-8"))
    model_sha = sha256_file(prod_dir / "production_model.joblib")
    checksum_ok = model_sha == manifest["artifact_sha256"]

    # Reload twice to verify deterministic reload
    eng1 = ProductionReadmissionEngine.load(prod_dir, icd10_csv=paths.icd10_csv)
    eng2 = ProductionReadmissionEngine.load(prod_dir, icd10_csv=paths.icd10_csv)

    raw_test = pd.read_csv(paths.test_csv, dtype={"encounter_id": str, "patient_id": str})
    sub_csv = pd.read_csv(paths.submission_csv, dtype={"encounter_id": str})

    p1 = eng1.predict_batch(raw_test, harmonize_duplicates=True)
    p2 = eng2.predict_batch(raw_test, harmonize_duplicates=True)
    reload_identical = bool(np.allclose(p1["risk_score"], p2["risk_score"], atol=1e-12))

    merged = p1[["encounter_id", "risk_score"]].merge(sub_csv, on="encounter_id", suffixes=("_recomputed", "_sub"))
    max_sub_diff = float(np.max(np.abs(merged["risk_score_recomputed"] - merged["risk_score_sub"])))
    submission_matches = bool(len(merged) == len(raw_test) and max_sub_diff <= 1e-6)

    # Single-encounter vs batch-harmonized distinction
    p_no_harm = eng1.predict_batch(raw_test, harmonize_duplicates=False)
    single_0 = eng1.predict_single(raw_test.iloc[0].to_dict())
    single_matches_unharmonized = bool(np.isclose(single_0["risk_score"], p_no_harm.iloc[0]["risk_score"], atol=1e-6))
    n_harm_changed = int((np.abs(p1["risk_score"] - p_no_harm["risk_score"]) > 1e-6).sum())

    # Feature schema check
    expected_features = get_feature_columns()
    schema_exact = manifest["feature_schema"] == expected_features

    # Robustness on exact final production model (extreme/missing/unseen)
    perturbed = raw_test.head(50).copy()
    for lc in LAB_COLS:
        perturbed.loc[:20, lc] = np.nan
    perturbed.loc[0, "department"] = "UNSEEN_DEPT_P3"
    perturbed.loc[1, "hb_g_dl"] = 148.0
    perturbed.loc[2, "creatinine_mg_dl"] = 27.0
    p_pert = eng1.predict_batch(perturbed)
    robust_ok = bool(np.isfinite(p_pert["risk_score"]).all() and p_pert["risk_score"].between(0.0, 1.0).all())

    report = {
        "model_version": manifest["model_version"],
        "checksum_verified": checksum_ok,
        "artifact_sha256": model_sha,
        "feature_schema_exact_match": schema_exact,
        "reload_determinism_ok": reload_identical,
        "submission_csv_matches_recomputed": submission_matches,
        "max_submission_diff": round(max_sub_diff, 9),
        "single_vs_unharmonized_batch_ok": single_matches_unharmonized,
        "n_test_encounters_adjusted_by_duplicate_harmonization": n_harm_changed,
        "production_robustness_ok": robust_ok,
    }
    with open(paths.reports_dir / "phase3_production_verification.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    return report


if __name__ == "__main__":
    print(json.dumps(run_production_verification_gate(), indent=2))
