"""Phase 2 out-of-sample fairness audit (with bootstrap CIs) and synthetic robustness/stress testing."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.features import BASELINE_NUM_FEATURES, engineer_features, get_feature_columns
from h3_readmission.modeling import (
    TARGET,
    _get_official_evaluate,
    evaluate_predictions,
    fit_and_predict_model,
)
from h3_readmission.phase2_calibration import _build_fullsize_26w_split, apply_calibrator
from h3_readmission.phase2_finalize import _fit_cb_custom, _fit_first_stay_oof_platt
from h3_readmission.preprocessing import LAB_COLS, preprocess_dataframe


def _bootstrap_subgroup_ci(
    y: np.ndarray,
    p: np.ndarray,
    sel: np.ndarray,
    official_evaluate,
    n_boot: int = 250,
    seed: int = 42,
) -> dict[str, list[float]]:
    rng = np.random.default_rng(seed)
    n = len(y)
    eces, recs = [], []
    for _ in range(n_boot):
        idx = rng.integers(0, n, size=n)
        yb, pb, sb = y[idx], p[idx], sel[idx]
        eces.append(official_evaluate.ece(yb, pb))
        if yb.sum() > 0:
            recs.append(float((sb * yb).sum() / yb.sum()))
    return {
        "ece_ci95": [round(float(np.quantile(eces, 0.025)), 4), round(float(np.quantile(eces, 0.975)), 4)],
        "recall50_ci95": [round(float(np.quantile(recs, 0.025)), 4), round(float(np.quantile(recs, 0.975)), 4)] if recs else [0.0, 0.0],
    }


def run_fairness_and_stress(paths: ProjectPaths | None = None, seed: int = 42) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    official_evaluate = _get_official_evaluate(paths)

    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})
    clean_train, _ = preprocess_dataframe(raw_train)
    dedup_train, _ = detect_same_stay_duplicates(clean_train)
    feat_train = engineer_features(dedup_train)
    full_cols = get_feature_columns()

    # Patient-disjoint 26-week test-like first-stay out-of-sample evaluation cohort (n=5,474)
    fit_df, val_df = _build_fullsize_26w_split(feat_train, selection_mode="first_stay", seed=seed)

    cb_model = _fit_cb_custom(fit_df, full_cols, seed=seed)
    p_cb_raw = np.clip(cb_model.predict_proba(val_df)[:, 1], 0.0, 1.0)
    cal_platt, _, _ = _fit_first_stay_oof_platt(fit_df, full_cols, seed=seed)
    p_cb_platt = apply_calibrator(cal_platt, p_cb_raw)
    p_base, _, _, _ = fit_and_predict_model("official_baseline_logreg", fit_df, val_df, BASELINE_NUM_FEATURES, seed=seed)

    val_with_age = val_df.merge(labels[["encounter_id", "age_band"]], on="encounter_id")
    fairness_summary: dict[str, Any] = {}
    for label_name, probs in [
        ("official_baseline", p_base),
        ("catboost_uncal", p_cb_raw),
        ("catboost_first_stay_oof_platt", p_cb_platt),
    ]:
        ev = evaluate_predictions(val_df, probs, labels, official_evaluate)
        sel = official_evaluate.weekly_selection(val_df[["discharge_week_start", TARGET]].assign(risk_score=probs)).to_numpy()
        y_all = val_df[TARGET].to_numpy().astype(int)
        sub_out: dict[str, Any] = {}
        for col in ["age_band", "sex", "payer_type"]:
            sub_out[col] = {}
            for lv, stats in ev["subgroups"][col].items():
                m = (val_with_age[col] == lv).to_numpy()
                ci = _bootstrap_subgroup_ci(y_all[m], probs[m], sel[m], official_evaluate, n_boot=250, seed=seed)
                sub_out[col][lv] = {
                    **stats,
                    "calibration_gap": round(float(stats["mean_predicted"] - stats["observed_rate"]), 4),
                    "within_group_selection_rate": round(float(sel[m].mean()), 4),
                    **ci,
                }
        fairness_summary[label_name] = sub_out

    # Robustness & Stress Tests on out-of-sample 26w validation cohort
    raw_val = raw_train[raw_train["encounter_id"].isin(set(val_df["encounter_id"]))].copy().reset_index(drop=True)
    val_labels = labels[labels["encounter_id"].isin(set(val_df["encounter_id"]))].copy()

    def _score_raw_perturbed(df_raw: pd.DataFrame, k_cap: int = 50) -> dict[str, Any]:
        c_df, _ = preprocess_dataframe(df_raw)
        f_df = engineer_features(c_df)
        p_raw = np.clip(cb_model.predict_proba(f_df)[:, 1], 0.0, 1.0)
        p_cal = apply_calibrator(cal_platt, p_raw)
        assert np.isfinite(p_cal).all() and (p_cal >= 0).all() and (p_cal <= 1).all()
        if k_cap == 50:
            ev = evaluate_predictions(f_df, p_cal, val_labels, official_evaluate)
            return {"primary_score": ev["primary_score"], "auc_pr": ev["auc_pr"], "recall_at_k": ev["recall_at_50"], "ece": ev["ece"], "n": len(f_df)}
        tmp = f_df[["discharge_week_start", TARGET]].copy()
        tmp["risk_score"] = p_cal
        recs = []
        for _, g in tmp.groupby("discharge_week_start", sort=True):
            if g[TARGET].sum() > 0:
                w = official_evaluate.expected_hits_top_k(g[TARGET].to_numpy(), g["risk_score"].to_numpy(), k_cap)
                recs.append(float((w * g[TARGET]).sum() / g[TARGET].sum()))
        return {
            "primary_score": None,
            "auc_pr": round(official_evaluate.average_precision(tmp[TARGET].to_numpy(), p_cal), 6),
            "recall_at_k": round(float(np.mean(recs)), 6),
            "ece": round(official_evaluate.ece(tmp[TARGET].to_numpy(), p_cal), 6),
            "n": len(f_df),
        }

    rng = np.random.default_rng(seed)
    stress_results: list[dict[str, Any]] = [
        {"scenario": "clean_26w_first_stay_oos", **_score_raw_perturbed(raw_val)},
    ]

    p_miss_labs = raw_val.copy()
    for lc in LAB_COLS:
        mask = rng.random(len(p_miss_labs)) < 0.20
        p_miss_labs.loc[mask, lc] = np.nan
    stress_results.append({"scenario": "plus_20pct_missing_labs", **_score_raw_perturbed(p_miss_labs)})

    p_miss_fu = raw_val.copy()
    p_miss_fu["followup_scheduled"] = np.nan
    stress_results.append({"scenario": "100pct_missing_followup", **_score_raw_perturbed(p_miss_fu)})

    p_unseen = raw_val.copy()
    p_unseen.loc[p_unseen.index[:100], "department"] = "NEW_TELEMED_WARD"
    p_unseen.loc[p_unseen.index[:100], "primary_dx_code"] = "Z99_UNKNOWN"
    stress_results.append({"scenario": "unseen_categories_and_dx", **_score_raw_perturbed(p_unseen)})

    p_unit = raw_val.copy()
    p_unit.loc[p_unit.index[:50], "hb_g_dl"] = 142.0
    p_unit.loc[p_unit.index[:50], "creatinine_mg_dl"] = 350.0
    p_unit.loc[p_unit.index[:50], "wbc_10e9_l"] = 11500.0
    stress_results.append({"scenario": "extreme_lab_unit_errors", **_score_raw_perturbed(p_unit)})

    stress_results.append({"scenario": "capacity_K25_per_week", **_score_raw_perturbed(raw_val, k_cap=25)})
    stress_results.append({"scenario": "capacity_K75_per_week", **_score_raw_perturbed(raw_val, k_cap=75)})

    out = {"cohort": "org_26w_first_stay_2024_12_02_to_2025_06_01", "fairness_audit": fairness_summary, "stress_tests": stress_results}
    with open(paths.reports_dir / "phase2_fairness_and_stress.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    res = run_fairness_and_stress()
    print("=== STRESS TESTS ===")
    print(pd.DataFrame(res["stress_tests"]).to_string(index=False))
