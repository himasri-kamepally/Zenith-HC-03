"""Phase 1 calibration, feature ablation, fairness audit, duplicate harmonization, and SHAP explainability."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd
import shap
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression as SkLogReg

from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.features import BASELINE_NUM_FEATURES, engineer_features, get_feature_columns
from h3_readmission.modeling import (
    TARGET,
    _get_official_evaluate,
    evaluate_predictions,
    fit_and_predict_model,
)
from h3_readmission.preprocessing import preprocess_dataframe
from h3_readmission.validation import (
    make_grouped_oof_folds,
    make_organizer_temporal_split,
    make_strict_temporal_holdout_split,
)


def _fit_oof_calibrator(
    model_name: str,
    fit_df: pd.DataFrame,
    feature_cols: list[str],
    method: str,
    seed: int = 42,
) -> Any:
    """Fit Platt (sigmoid) or Isotonic calibrator strictly on 5-fold entity-grouped OOF of fit_df."""
    folds = make_grouped_oof_folds(fit_df, group_col="entity_patient_id", n_folds=5, seed=seed)
    oof_p = np.zeros(len(fit_df))
    for f in range(5):
        p_f, _, _, _ = fit_and_predict_model(model_name, fit_df[folds != f], fit_df[folds == f], feature_cols, seed=seed)
        oof_p[folds == f] = p_f
    y = fit_df[TARGET].to_numpy().astype(int)
    eps = 1e-6
    oof_clipped = np.clip(oof_p, eps, 1.0 - eps)
    if method == "sigmoid":
        logits = np.log(oof_clipped / (1.0 - oof_clipped)).reshape(-1, 1)
        cal = SkLogReg(max_iter=1000)
        cal.fit(logits, y)
        return ("sigmoid", cal)
    if method == "isotonic":
        cal = IsotonicRegression(out_of_bounds="clip")
        cal.fit(oof_p, y)
        return ("isotonic", cal)
    raise ValueError(f"Unknown calibration method: {method}")


def _apply_calibrator(cal_obj: tuple[str, Any], probs: np.ndarray) -> np.ndarray:
    kind, cal = cal_obj
    eps = 1e-6
    if kind == "sigmoid":
        p_c = np.clip(probs, eps, 1.0 - eps)
        logits = np.log(p_c / (1.0 - p_c)).reshape(-1, 1)
        return np.clip(cal.predict_proba(logits)[:, 1], 0.0, 1.0)
    return np.clip(cal.predict(probs), 0.0, 1.0)


def run_phase1_analyses(paths: ProjectPaths | None = None, seed: int = 42) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    official_evaluate = _get_official_evaluate(paths)

    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})
    clean_train, _ = preprocess_dataframe(raw_train)
    dedup_train, _ = detect_same_stay_duplicates(clean_train)
    feat_train = engineer_features(dedup_train)

    strict_split = make_strict_temporal_holdout_split(feat_train, seed=seed)
    fit_df, dev_df = strict_split.fit_df, strict_split.val_df
    full_cols = get_feature_columns()

    # 1. Calibration & Class Weighting Experiments
    calibration_results = []
    for m_name in ["improved_logreg", "catboost", "lightgbm", "xgboost"]:
        raw_p, _, _, _ = fit_and_predict_model(m_name, fit_df, dev_df, full_cols, seed=seed)
        m_raw = evaluate_predictions(dev_df, raw_p, labels, official_evaluate)
        calibration_results.append({
            "model": m_name, "calibration": "uncalibrated", "class_weight": "none",
            "primary_score": m_raw["primary_score"], "auc_pr": m_raw["auc_pr"],
            "recall_at_50": m_raw["recall_at_50"], "ece": m_raw["ece"], "brier": m_raw["brier"], "roc_auc": m_raw["roc_auc"],
        })
        for method in ["sigmoid", "isotonic"]:
            cal_obj = _fit_oof_calibrator(m_name, fit_df, full_cols, method=method, seed=seed)
            cal_p = _apply_calibrator(cal_obj, raw_p)
            m_cal = evaluate_predictions(dev_df, cal_p, labels, official_evaluate)
            calibration_results.append({
                "model": m_name, "calibration": method, "class_weight": "none",
                "primary_score": m_cal["primary_score"], "auc_pr": m_cal["auc_pr"],
                "recall_at_50": m_cal["recall_at_50"], "ece": m_cal["ece"], "brier": m_cal["brier"], "roc_auc": m_cal["roc_auc"],
            })

    # Class-weight balanced comparison on lightgbm & improved_logreg
    for m_name in ["improved_logreg", "lightgbm"]:
        bal_p, _, _, _ = fit_and_predict_model(m_name, fit_df, dev_df, full_cols, seed=seed, class_weight="balanced")
        m_bal = evaluate_predictions(dev_df, bal_p, labels, official_evaluate)
        calibration_results.append({
            "model": m_name, "calibration": "uncalibrated", "class_weight": "balanced",
            "primary_score": m_bal["primary_score"], "auc_pr": m_bal["auc_pr"],
            "recall_at_50": m_bal["recall_at_50"], "ece": m_bal["ece"], "brier": m_bal["brier"], "roc_auc": m_bal["roc_auc"],
        })

    # 2. Feature Group Ablation (using lightgbm on strict_dev_val)
    ablation_specs = [
        ("baseline_num_only", BASELINE_NUM_FEATURES),
        ("utilization_only", get_feature_columns(["utilization"])),
        ("dx_proc_only", get_feature_columns(["dx_proc"])),
        ("adm_disch_only", get_feature_columns(["adm_disch"])),
        ("labs_only", get_feature_columns(["labs"])),
        ("demographics_only", get_feature_columns(["demographics"])),
        ("full_minus_interactions", get_feature_columns(["utilization", "dx_proc", "adm_disch", "labs", "demographics"])),
        ("full_minus_sex", get_feature_columns(include_sex=False)),
        ("full_minus_payer", get_feature_columns(include_payer=False)),
        ("full_minus_age", get_feature_columns(include_age=False)),
        ("full_minus_sex_and_payer", get_feature_columns(include_sex=False, include_payer=False)),
        ("full_feature_set", full_cols),
    ]
    ablation_results = []
    for abl_name, cols in ablation_specs:
        p_abl, _, _, _ = fit_and_predict_model("lightgbm", fit_df, dev_df, cols, seed=seed)
        m_abl = evaluate_predictions(dev_df, p_abl, labels, official_evaluate)
        ablation_results.append({
            "ablation": abl_name, "n_features": len(cols),
            "primary_score": m_abl["primary_score"], "auc_pr": m_abl["auc_pr"],
            "recall_at_50": m_abl["recall_at_50"], "ece": m_abl["ece"], "roc_auc": m_abl["roc_auc"],
        })

    # 3. Duplicate Score Harmonization Sensitivity on Organizer Temporal Val (has raw duplicate pairs)
    org_split = make_organizer_temporal_split(feat_train)
    p_org, _, _, _ = fit_and_predict_model("lightgbm", org_split.fit_df, org_split.val_df, full_cols, seed=seed)
    m_org_raw = evaluate_predictions(org_split.val_df, p_org, labels, official_evaluate)
    val_harm = org_split.val_df[["encounter_id", "entity_patient_id"]].copy()
    val_harm["p"] = p_org
    val_harm["p_harm"] = val_harm.groupby("entity_patient_id")["p"].transform("mean")
    m_org_harm = evaluate_predictions(org_split.val_df, val_harm["p_harm"].to_numpy(), labels, official_evaluate)
    dup_sensitivity = {
        "n_val_encounters": int(len(org_split.val_df)),
        "n_val_entities": int(org_split.val_df["entity_patient_id"].nunique()),
        "raw_primary": m_org_raw["primary_score"],
        "harmonized_primary": m_org_harm["primary_score"],
        "max_abs_diff_after_harmonization": round(float(np.max(np.abs(val_harm["p"] - val_harm["p_harm"]))), 6),
    }

    # 4. Fairness Subgroup Audit on strict_dev_val (LightGBM vs Baseline)
    p_lgb_dev, _, _, lgb_wrapper = fit_and_predict_model("lightgbm", fit_df, dev_df, full_cols, seed=seed)
    m_lgb_dev = evaluate_predictions(dev_df, p_lgb_dev, labels, official_evaluate)
    # Add within-group selection rate
    sel_lgb = official_evaluate.weekly_selection(dev_df[["discharge_week_start", TARGET]].assign(risk_score=p_lgb_dev))
    fairness_audit = {}
    dev_with_labels = dev_df.merge(labels[["encounter_id", "age_band"]], on="encounter_id")
    for col in ["age_band", "sex", "payer_type"]:
        fairness_audit[col] = {}
        for lv, stats in m_lgb_dev["subgroups"][col].items():
            mask = (dev_with_labels[col] == lv).to_numpy()
            within_sel = float(sel_lgb.to_numpy()[mask].mean()) if mask.any() else 0.0
            fairness_audit[col][lv] = {**stats, "within_group_selection_rate": round(within_sel, 4)}

    # 5. SHAP Explainability (global top 15 + 3 high-risk patient explanations)
    X_dev_prep = lgb_wrapper._prepare_X(dev_df, fit=False)
    explainer = shap.TreeExplainer(lgb_wrapper.model)
    shap_vals = explainer.shap_values(X_dev_prep)
    if isinstance(shap_vals, list):
        shap_vals = shap_vals[1]
    mean_abs_shap = np.abs(shap_vals).mean(axis=0)
    top_idx = np.argsort(-mean_abs_shap)[:15]
    global_shap = [
        {"feature": str(X_dev_prep.columns[i]), "mean_abs_shap": round(float(mean_abs_shap[i]), 5)}
        for i in top_idx
    ]

    top_patients_idx = np.argsort(-p_lgb_dev)[:3]
    patient_explanations = []
    for idx in top_patients_idx:
        row_shap = shap_vals[idx]
        pos_idx = np.argsort(-row_shap)[:4]
        neg_idx = np.argsort(row_shap)[:2]
        patient_explanations.append({
            "encounter_id": str(dev_df.iloc[idx]["encounter_id"]),
            "predicted_prob": round(float(p_lgb_dev[idx]), 4),
            "observed_unplanned_30d": int(dev_df.iloc[idx][TARGET]),
            "top_positive_drivers": [
                {"feature": str(X_dev_prep.columns[j]), "value": str(X_dev_prep.iloc[idx, j]), "shap_log_odds": round(float(row_shap[j]), 4)}
                for j in pos_idx
            ],
            "top_protective_drivers": [
                {"feature": str(X_dev_prep.columns[j]), "value": str(X_dev_prep.iloc[idx, j]), "shap_log_odds": round(float(row_shap[j]), 4)}
                for j in neg_idx
            ],
        })

    out = {
        "calibration_and_class_weight": calibration_results,
        "feature_ablation": ablation_results,
        "duplicate_harmonization": dup_sensitivity,
        "fairness_audit_lightgbm": fairness_audit,
        "global_shap_top15": global_shap,
        "patient_shap_examples": patient_explanations,
    }
    with open(paths.reports_dir / "phase1_analyses.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    res = run_phase1_analyses()
    print("=== CALIBRATION ===")
    print(pd.DataFrame(res["calibration_and_class_weight"]).to_string(index=False))
    print("\n=== ABLATION ===")
    print(pd.DataFrame(res["feature_ablation"]).to_string(index=False))
    print("\n=== GLOBAL SHAP TOP 10 ===")
    print(pd.DataFrame(res["global_shap_top15"][:10]).to_string(index=False))
