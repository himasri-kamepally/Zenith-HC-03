"""Locked final evaluation, production model training, manifest generation, and final submission."""

from __future__ import annotations

import json
import platform
import time
from typing import Any

import numpy as np
import pandas as pd
import sklearn

from h3_readmission import __version__ as pkg_version
from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.engine import CatBoostProdWrapper, ProductionReadmissionEngine, sha256_file
from h3_readmission.features import BASELINE_NUM_FEATURES, CATEGORICAL_FEATURES, engineer_features, get_feature_columns
from h3_readmission.modeling import TARGET, _get_official_evaluate, evaluate_predictions, fit_and_predict_model
from h3_readmission.phase2_calibration import apply_calibrator, fit_calibrator
from h3_readmission.preprocessing import preprocess_dataframe
from h3_readmission.validation import make_strict_temporal_holdout_split

FROZEN_CB_PARAMS = {"iterations": 700, "learning_rate": 0.03, "depth": 4, "l2_leaf_reg": 10.0}
FROZEN_SEED = 42


def _fit_cb_custom(fit_df: pd.DataFrame, feature_cols: list[str], seed: int = FROZEN_SEED) -> CatBoostProdWrapper:
    from catboost import CatBoostClassifier

    cat_cols = [c for c in feature_cols if c in CATEGORICAL_FEATURES]
    num_cols = [c for c in feature_cols if c not in CATEGORICAL_FEATURES]
    ordered_cols = num_cols + cat_cols
    y_fit = fit_df[TARGET].to_numpy().astype(int)

    X_tr = fit_df[ordered_cols].copy()
    for c in num_cols:
        X_tr[c] = pd.to_numeric(X_tr[c], errors="coerce").astype(float)
    for c in cat_cols:
        X_tr[c] = X_tr[c].fillna("MISSING").astype(str)

    cb = CatBoostClassifier(random_seed=seed, verbose=0, thread_count=-1, **FROZEN_CB_PARAMS)
    cb.fit(X_tr, y_fit, cat_features=cat_cols)
    return CatBoostProdWrapper(cb, num_cols, cat_cols)


def run_locked_eval_and_build_production(paths: ProjectPaths | None = None) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    prod_dir = paths.project_root / "models" / "production"
    prod_dir.mkdir(parents=True, exist_ok=True)
    official_evaluate = _get_official_evaluate(paths)

    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})
    raw_test = pd.read_csv(paths.test_csv, dtype={"encounter_id": str, "patient_id": str})

    clean_train, _ = preprocess_dataframe(raw_train)
    dedup_train, _ = detect_same_stay_duplicates(clean_train)
    feat_train = engineer_features(dedup_train)
    full_cols = get_feature_columns()

    # 1. Locked Evaluation on protected_holdout (fit on strict_fit + dev_val <= 2025-02-01? No: fit on strict_fit to match dev protocol, OR fit on <= 2025-02-01 with 30-day buffer!)
    # Use strict_split: fit_df (<= 2024-11-02) + val_df (2024-12-02..2025-03-02) -> to keep exact same model capacity as dev, evaluate fit_df -> holdout_df!
    strict_split = make_strict_temporal_holdout_split(feat_train, seed=FROZEN_SEED)
    fit_df = strict_split.fit_df
    holdout_df = strict_split.holdout_df
    assert holdout_df is not None

    # Baseline on locked holdout
    p_base_hold, _, _, _ = fit_and_predict_model("official_baseline_logreg", fit_df, holdout_df, BASELINE_NUM_FEATURES, seed=FROZEN_SEED)
    m_base_hold = evaluate_predictions(holdout_df, p_base_hold, labels, official_evaluate)

    # Frozen Champion on locked holdout
    cb_hold_model = _fit_cb_custom(fit_df, full_cols, seed=FROZEN_SEED)
    fit_idx_prior = float(fit_df.sample(frac=1, random_state=FROZEN_SEED).drop_duplicates("entity_patient_id")[TARGET].mean())
    cal_hold = fit_calibrator(np.zeros(len(fit_df)), fit_df[TARGET].to_numpy().astype(int), "intercept_prior", target_prior=fit_idx_prior)
    p_cb_hold_raw = np.clip(cb_hold_model.predict_proba(holdout_df)[:, 1], 0.0, 1.0)
    p_cb_hold_cal = apply_calibrator(cal_hold, p_cb_hold_raw)
    m_cb_hold_raw = evaluate_predictions(holdout_df, p_cb_hold_raw, labels, official_evaluate)
    m_cb_hold_cal = evaluate_predictions(holdout_df, p_cb_hold_cal, labels, official_evaluate)

    locked_eval = {
        "cohort": "protected_holdout_2025_03_03_to_2025_06_01",
        "n_encounters": int(len(holdout_df)),
        "prevalence": round(float(holdout_df[TARGET].mean()), 4),
        "baseline_logreg": {k: m_base_hold[k] for k in ["primary_score", "auc_pr", "recall_at_50", "ece", "roc_auc", "brier"]},
        "frozen_cb_d4_l2_10_uncal": {k: m_cb_hold_raw[k] for k in ["primary_score", "auc_pr", "recall_at_50", "ece", "roc_auc", "brier"]},
        "frozen_cb_d4_l2_10_cal": {k: m_cb_hold_cal[k] for k in ["primary_score", "auc_pr", "recall_at_50", "ece", "roc_auc", "brier"]},
        "subgroups_cal": m_cb_hold_cal["subgroups"],
    }

    # 2. Train Final Production Model on ALL eligible labeled training data (n=20,044)
    t0 = time.perf_counter()
    prod_cb = _fit_cb_custom(feat_train, full_cols, seed=FROZEN_SEED)
    # Estimate index-stay prior strictly from train.csv (1 random stay per entity_patient_id)
    full_idx_prior = float(feat_train.sample(frac=1, random_state=FROZEN_SEED).drop_duplicates("entity_patient_id")[TARGET].mean())
    prod_cal = fit_calibrator(np.zeros(len(feat_train)), feat_train[TARGET].to_numpy().astype(int), "intercept_prior", target_prior=full_idx_prior)
    train_sec = round(time.perf_counter() - t0, 2)

    manifest = {
        "model_version": "h3_prod_v1.0.0",
        "package_version": pkg_version,
        "algorithm": "CatBoostClassifier",
        "hyperparameters": FROZEN_CB_PARAMS,
        "seed": FROZEN_SEED,
        "calibration_method": "intercept_index_prior",
        "calibration_source_prior": round(float(feat_train[TARGET].mean()), 6),
        "calibration_target_index_prior": round(full_idx_prior, 6),
        "duplicate_harmonization": "HIGH-confidence mean probability",
        "n_features": len(full_cols),
        "feature_schema": full_cols,
        "training_rows": int(len(feat_train)),
        "training_data_sha256": sha256_file(paths.train_csv),
        "icd10_ref_sha256": sha256_file(paths.icd10_csv),
        "training_duration_sec": train_sec,
        "software_versions": {
            "python": platform.python_version(),
            "scikit_learn": sklearn.__version__,
            "pandas": pd.__version__,
            "numpy": np.__version__,
        },
    }

    engine = ProductionReadmissionEngine(
        components=[{
            "name": "catboost_d4_l2_10",
            "weight": 1.0,
            "model": prod_cb,
            "calibrator": prod_cal,
            "feature_cols": full_cols,
        }],
        version="h3_prod_v1.0.0",
        manifest=manifest,
    )
    engine.save(prod_dir)

    # 3. Generate Final Official Test Predictions (submission/H3_predictions.csv)
    t1 = time.perf_counter()
    preds_df = engine.predict_batch(raw_test, harmonize_duplicates=True)
    inf_ms = round((time.perf_counter() - t1) * 1000.0, 2)

    sub_out = preds_df[["encounter_id", "risk_score"]].copy()
    sub_out.to_csv(paths.submission_csv, index=False)

    # Validate against official evaluate.py loader
    loaded_sub = official_evaluate.load_submission(str(paths.submission_csv))
    assert len(loaded_sub) == len(raw_test)
    assert set(loaded_sub["encounter_id"]) == set(raw_test["encounter_id"])

    summary = {
        "locked_holdout_evaluation": locked_eval,
        "production_manifest": engine.manifest,
        "test_submission_summary": {
            "path": str(paths.submission_csv),
            "n_rows": int(len(sub_out)),
            "batch_inference_ms": inf_ms,
            "n_high_conf_dup_encounters_harmonized": int((preds_df["duplicate_confidence"] == "HIGH").sum()),
            "risk_score_min": round(float(sub_out["risk_score"].min()), 6),
            "risk_score_mean": round(float(sub_out["risk_score"].mean()), 6),
            "risk_score_max": round(float(sub_out["risk_score"].max()), 6),
        },
    }
    with open(paths.reports_dir / "phase2_final_evaluation_and_production.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


if __name__ == "__main__":
    res = run_locked_eval_and_build_production()
    print("=== LOCKED HOLDOUT EVALUATION ===")
    print(json.dumps(res["locked_holdout_evaluation"], indent=2))
    print("\n=== TEST SUBMISSION SUMMARY ===")
    print(json.dumps(res["test_submission_summary"], indent=2))
