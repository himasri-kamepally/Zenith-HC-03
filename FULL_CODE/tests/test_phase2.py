"""Automated Phase 2 tests covering production engine, manifest checksums, calibration separation, explanations, and submission."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from h3_readmission.config import get_paths
from h3_readmission.engine import ProductionReadmissionEngine, sha256_file
from h3_readmission.phase2_audit import run_exposure_and_shift_audit
from h3_readmission.phase2_calibration import apply_calibrator, fit_calibrator

PATHS = get_paths()
PROD_DIR = PATHS.project_root / "models" / "production"


def test_validation_exposure_and_temporal_buffer():
    res = run_exposure_and_shift_audit(PATHS)
    buf = res["exposure_audit"]["buffer_verification"]
    assert buf["strict_buffer_days"] == 30
    cohorts = {c["cohort"]: c for c in res["exposure_audit"]["cohorts_checked"]}
    assert cohorts["strict_fit"]["holdout_encounter_overlap"] == 0
    assert cohorts["strict_fit"]["holdout_entity_overlap"] == 0
    assert cohorts["strict_dev_val"]["holdout_encounter_overlap"] == 0
    assert cohorts["strict_dev_val"]["holdout_entity_overlap"] == 0


def test_calibration_separation_and_monotonicity():
    y = np.array([0, 0, 0, 1, 0, 1, 0, 0, 1, 0])
    p = np.array([0.05, 0.1, 0.15, 0.7, 0.2, 0.8, 0.1, 0.12, 0.6, 0.08])
    cal = fit_calibrator(p, y, "intercept_prior", target_prior=0.07)
    p_cal = apply_calibrator(cal, p)
    assert np.all(np.diff(p_cal[np.argsort(p)]) >= -1e-12)
    assert np.all((p_cal >= 0.0) & (p_cal <= 1.0))


def test_production_manifest_checksum_and_reload(tmp_path):
    assert (PROD_DIR / "production_model.joblib").exists()
    assert (PROD_DIR / "manifest.json").exists()
    manifest = json.loads((PROD_DIR / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["artifact_sha256"] == sha256_file(PROD_DIR / "production_model.joblib")
    assert manifest["n_features"] == 95
    assert manifest["training_rows"] == 20044

    engine = ProductionReadmissionEngine.load(PROD_DIR, icd10_csv=PATHS.icd10_csv)
    assert engine.version == manifest["model_version"]


def test_production_single_vs_batch_and_duplicate_harmonization():
    engine = ProductionReadmissionEngine.load(PROD_DIR, icd10_csv=PATHS.icd10_csv)
    test_df = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str, "patient_id": str}).head(50)

    batch_no_harm = engine.predict_batch(test_df, harmonize_duplicates=False)
    single_0 = engine.predict_single(test_df.iloc[0].to_dict())
    assert np.isclose(batch_no_harm.iloc[0]["risk_score"], single_0["risk_score"], atol=1e-6)
    assert np.isclose(batch_no_harm.iloc[0]["raw_risk_score"], single_0["raw_risk_score"], atol=1e-6)

    # Create a synthetic HIGH-confidence duplicate pair and verify harmonization equalizes risk_score
    dup_pair = test_df.iloc[[0, 0]].copy().reset_index(drop=True)
    dup_pair.loc[1, "encounter_id"] = "IPD-SYNTHDUP2"
    dup_pair.loc[1, "patient_id"] = "UHID-SYNTHDUP2"
    dup_pair.loc[1, "age"] = int(dup_pair.loc[0, "age"]) + 1
    harm_out = engine.predict_batch(dup_pair, harmonize_duplicates=True)
    assert harm_out.loc[0, "duplicate_confidence"] == "HIGH"
    assert harm_out.loc[1, "duplicate_confidence"] == "HIGH"
    assert np.isclose(harm_out.loc[0, "risk_score"], harm_out.loc[1, "risk_score"], atol=1e-6)


def test_production_robustness_unseen_and_extreme_inputs():
    engine = ProductionReadmissionEngine.load(PROD_DIR, icd10_csv=PATHS.icd10_csv)
    test_df = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str, "patient_id": str}).head(5).copy()
    test_df.loc[0, "department"] = "UNSEEN_CLINIC"
    test_df.loc[0, "hb_g_dl"] = 145.0
    test_df.loc[0, "creatinine_mg_dl"] = 27.0
    test_df.loc[0, "followup_scheduled"] = np.nan

    res = engine.predict_batch(test_df)
    assert np.isfinite(res["risk_score"]).all()
    assert res["risk_score"].between(0.0, 1.0).all()
    assert "hb unit error auto-normalized" in res.loc[0, "data_quality_warnings"]
    assert "creatinine in ambiguous range" in res.loc[0, "data_quality_warnings"]


def test_explanation_fidelity_and_disclaimers():
    engine = ProductionReadmissionEngine.load(PROD_DIR, icd10_csv=PATHS.icd10_csv)
    test_df = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str, "patient_id": str})
    rec = test_df.iloc[0].to_dict()
    exp = engine.explain_patient(rec)
    assert exp["encounter_id"] == rec["encounter_id"]
    assert 0.0 <= exp["calibrated_risk_score"] <= 1.0
    assert len(exp["observed_patient_facts"]) >= 4
    assert len(exp["model_associations_not_causal"]["risk_increasing"]) > 0
    assert len(exp["clinician_reviewed_suggestions"]) >= 1
    assert "Decision-support only" in exp["disclaimer"]


def test_final_submission_complete_and_valid():
    sub_path = PATHS.submission_csv
    sample_path = PATHS.pack_dir / "sample_submission.csv"
    test_df = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str})
    sample_df = pd.read_csv(sample_path, dtype={"encounter_id": str})

    pack_dir = str(PATHS.pack_dir)
    if pack_dir not in sys.path:
        sys.path.insert(0, pack_dir)
    import evaluate as official_evaluate  # type: ignore

    sub = official_evaluate.load_submission(str(sub_path))
    assert list(sub.columns) == ["encounter_id", "risk_score"]
    assert len(sub) == 5486 == len(test_df) == len(sample_df)
    assert set(sub["encounter_id"]) == set(test_df["encounter_id"])
    assert np.isfinite(sub["risk_score"]).all()
    assert sub["risk_score"].between(0.0, 1.0).all()
    # Must NOT be constant like sample_submission
    assert sub["risk_score"].std() > 0.02
