"""Phase 2 probability calibration experiments across patient-disjoint temporal validation splits."""

from __future__ import annotations

import json
import warnings
from typing import Any

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression as SkLogReg
from sklearn.metrics import log_loss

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
from h3_readmission.validation import make_grouped_oof_folds, make_strict_temporal_holdout_split


def _logit(p: np.ndarray) -> np.ndarray:
    pc = np.clip(p, 1e-6, 1.0 - 1.0e-6)
    return np.log(pc / (1.0 - pc))


def _expit(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))


def calibration_intercept_slope(y: np.ndarray, p: np.ndarray) -> tuple[float, float]:
    """Logistic calibration intercept and slope."""
    z = _logit(p).reshape(-1, 1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        lr = SkLogReg(C=1e6, max_iter=1000)
        lr.fit(z, y)
    slope = float(lr.coef_[0, 0])
    intercept = float(lr.intercept_[0])
    return intercept, slope


def fit_calibrator(oof_p: np.ndarray, y: np.ndarray, method: str, target_prior: float | None = None) -> tuple[str, Any]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        if method == "intercept_prior":
            assert target_prior is not None
            p_src = float(np.mean(y))
            delta = float(np.log(target_prior / (1.0 - target_prior)) - np.log(p_src / (1.0 - p_src)))
            return ("intercept_prior", delta)
        if method == "sigmoid":
            lr = SkLogReg(C=1e4, max_iter=1000)
            lr.fit(_logit(oof_p).reshape(-1, 1), y)
            return ("sigmoid", lr)
        if method == "isotonic":
            iso = IsotonicRegression(out_of_bounds="clip")
            iso.fit(oof_p, y)
            return ("isotonic", iso)
        if method == "beta":
            pc = np.clip(oof_p, 1e-6, 1.0 - 1e-6)
            X_beta = np.column_stack([np.log(pc), -np.log(1.0 - pc)])
            lr = SkLogReg(C=1e4, max_iter=1000)
            lr.fit(X_beta, y)
            return ("beta", lr)
    raise ValueError(f"Unknown calibration method: {method}")


def apply_calibrator(cal_obj: tuple[str, Any] | None, p: np.ndarray) -> np.ndarray:
    if cal_obj is None:
        return np.clip(p, 0.0, 1.0)
    kind, obj = cal_obj
    if kind == "identity":
        return np.clip(p, 0.0, 1.0)
    if kind == "intercept_prior":
        return np.clip(_expit(_logit(p) + float(obj)), 0.0, 1.0)
    if kind == "sigmoid":
        return np.clip(obj.predict_proba(_logit(p).reshape(-1, 1))[:, 1], 0.0, 1.0)
    if kind == "isotonic":
        return np.clip(obj.predict(p), 0.0, 1.0)
    if kind == "beta":
        pc = np.clip(p, 1e-6, 1.0 - 1e-6)
        X_beta = np.column_stack([np.log(pc), -np.log(1.0 - pc)])
        return np.clip(obj.predict_proba(X_beta)[:, 1], 0.0, 1.0)
    raise ValueError(f"Unknown calibrator kind: {kind}")


def _build_unbiased_entity_split(
    feat_df: pd.DataFrame,
    fit_end: str,
    val_start: str,
    selection_mode: str,
    seed: int = 42,
    val_frac: float = 0.30,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Partition entity_patient_id BEFORE time-filtering to avoid future-stay exclusion bias."""
    rng = np.random.default_rng(seed)
    all_ents = np.array(sorted(feat_df["entity_patient_id"].unique()))
    perm = rng.permutation(all_ents)
    n_val = int(val_frac * len(perm))
    val_ents = set(perm[:n_val])
    fit_ents = set(perm[n_val:])

    fit_df = feat_df[(feat_df["entity_patient_id"].isin(fit_ents)) & (feat_df["discharge_date"] <= fit_end)].reset_index(drop=True)
    v_win = feat_df[(feat_df["entity_patient_id"].isin(val_ents)) & (feat_df["discharge_date"] >= val_start)].copy()
    if selection_mode == "first_stay":
        val_df = (
            v_win.sort_values(["discharge_date", "admit_date", "encounter_id"])
            .drop_duplicates("entity_patient_id", keep="first")
            .sort_values("discharge_date")
            .reset_index(drop=True)
        )
    elif selection_mode == "random_stay":
        val_df = (
            v_win.sample(frac=1, random_state=seed)
            .drop_duplicates("entity_patient_id")
            .sort_values("discharge_date")
            .reset_index(drop=True)
        )
    else:
        raise ValueError(selection_mode)
    return fit_df, val_df


def _build_fullsize_26w_split(
    feat_df: pd.DataFrame,
    selection_mode: str,
    seed: int = 42,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Test-scale 26-week temporal split (~210/week) matching test cohort weekly capacity scale."""
    v_win = feat_df[feat_df["discharge_date"] >= "2024-12-02"].copy()
    if selection_mode == "first_stay":
        val_df = (
            v_win.sort_values(["discharge_date", "admit_date", "encounter_id"])
            .drop_duplicates("entity_patient_id", keep="first")
            .sort_values("discharge_date")
            .reset_index(drop=True)
        )
    elif selection_mode == "random_stay":
        val_df = (
            v_win.sample(frac=1, random_state=seed)
            .drop_duplicates("entity_patient_id")
            .sort_values("discharge_date")
            .reset_index(drop=True)
        )
    else:
        raise ValueError(selection_mode)
    val_ents = set(val_df["entity_patient_id"])
    fit_df = feat_df[(feat_df["discharge_date"] <= "2024-11-02") & (~feat_df["entity_patient_id"].isin(val_ents))].reset_index(drop=True)
    return fit_df, val_df


def run_calibration_experiments(paths: ProjectPaths | None = None, seed: int = 42) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    official_evaluate = _get_official_evaluate(paths)

    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})
    raw_test = pd.read_csv(paths.test_csv, dtype={"encounter_id": str, "patient_id": str})

    clean_train, _ = preprocess_dataframe(raw_train)
    dedup_train, _ = detect_same_stay_duplicates(clean_train)
    feat_train = engineer_features(dedup_train)
    full_cols = get_feature_columns()

    strict_split = make_strict_temporal_holdout_split(feat_train, seed=seed)
    splits: list[tuple[str, pd.DataFrame, pd.DataFrame]] = [
        ("unbiased_26w_first_stay_s42", *_build_unbiased_entity_split(feat_train, "2024-11-02", "2024-12-02", "first_stay", seed=42)),
        ("unbiased_26w_random_stay_s42", *_build_unbiased_entity_split(feat_train, "2024-11-02", "2024-12-02", "random_stay", seed=42)),
        ("unbiased_26w_first_stay_s101", *_build_unbiased_entity_split(feat_train, "2024-11-02", "2024-12-02", "first_stay", seed=101)),
        ("unbiased_13w_late_first_stay_s42", *_build_unbiased_entity_split(feat_train, "2025-02-01", "2025-03-03", "first_stay", seed=42)),
        ("org_26w_first_stay_fullsize", *_build_fullsize_26w_split(feat_train, "first_stay", seed=seed)),
        ("org_26w_random_stay_fullsize", *_build_fullsize_26w_split(feat_train, "random_stay", seed=seed)),
        ("existing_protected_holdout", strict_split.fit_df, strict_split.holdout_df),
    ]

    results: list[dict[str, Any]] = []
    for split_name, fit_df, val_df in splits:
        assert val_df is not None
        y_fit = fit_df[TARGET].to_numpy().astype(int)
        y_val = val_df[TARGET].to_numpy().astype(int)

        # Baseline logistic regression on same exact patient-disjoint split
        p_base, _, _, _ = fit_and_predict_model("official_baseline_logreg", fit_df, val_df, BASELINE_NUM_FEATURES, seed=seed)
        ev_base = evaluate_predictions(val_df, p_base, labels, official_evaluate)
        ll_base = float(log_loss(y_val, np.clip(p_base, 1e-6, 1.0 - 1e-6)))
        inter_b, slope_b = calibration_intercept_slope(y_val, p_base)
        results.append({
            "split": split_name,
            "model": "official_baseline_logreg",
            "calibration": "uncalibrated",
            "primary_score": ev_base["primary_score"],
            "auc_pr": ev_base["auc_pr"],
            "recall_at_50": ev_base["recall_at_50"],
            "ece": ev_base["ece"],
            "brier": ev_base["brier"],
            "roc_auc": ev_base["roc_auc"],
            "log_loss": round(ll_base, 6),
            "obs_rate": round(float(np.mean(y_val)), 4),
            "mean_pred": round(float(np.mean(p_base)), 4),
            "cal_intercept": round(inter_b, 3),
            "cal_slope": round(slope_b, 3),
        })

        # CatBoost 5-fold grouped OOF on fit_df
        folds = make_grouped_oof_folds(fit_df, group_col="entity_patient_id", n_folds=5, seed=seed)
        oof_p = np.zeros(len(fit_df))
        for f in range(5):
            pf, _, _, _ = fit_and_predict_model("catboost", fit_df[folds != f], fit_df[folds == f], full_cols, seed=seed)
            oof_p[folds == f] = pf
        raw_val_p, _, _, _ = fit_and_predict_model("catboost", fit_df, val_df, full_cols, seed=seed)

        rand_mask = fit_df["encounter_id"].isin(
            set(fit_df.sample(frac=1, random_state=seed).drop_duplicates("entity_patient_id")["encounter_id"])
        ).to_numpy()
        first_mask = fit_df["encounter_id"].isin(
            set(fit_df.sort_values(["discharge_date", "admit_date", "encounter_id"]).drop_duplicates("entity_patient_id", keep="first")["encounter_id"])
        ).to_numpy()

        fit_rand_prior = float(fit_df.loc[rand_mask, TARGET].mean())
        fit_first_prior = float(fit_df.loc[first_mask, TARGET].mean())

        methods: list[tuple[str, tuple[str, Any] | None]] = [
            ("intercept_index_prior_rand", fit_calibrator(oof_p, y_fit, "intercept_prior", target_prior=fit_rand_prior)),
            ("unshifted_catboost_raw", None),
            ("multistay_oof_platt", fit_calibrator(oof_p, y_fit, "sigmoid")),
            ("first_stay_oof_platt", fit_calibrator(oof_p[first_mask], y_fit[first_mask], "sigmoid")),
            ("multistay_oof_isotonic", fit_calibrator(oof_p, y_fit, "isotonic")),
            ("multistay_oof_beta", fit_calibrator(oof_p, y_fit, "beta")),
            ("first_stay_prior_shift", fit_calibrator(oof_p, y_fit, "intercept_prior", target_prior=fit_first_prior)),
            ("prior_12pct_shift", fit_calibrator(oof_p, y_fit, "intercept_prior", target_prior=0.12)),
        ]
        for cal_name, cal_obj in methods:
            p_eval = raw_val_p if cal_obj is None else apply_calibrator(cal_obj, raw_val_p)
            ev = evaluate_predictions(val_df, p_eval, labels, official_evaluate)
            ll = float(log_loss(y_val, np.clip(p_eval, 1e-6, 1.0 - 1e-6)))
            inter, slope = calibration_intercept_slope(y_val, p_eval)
            results.append({
                "split": split_name,
                "model": "catboost",
                "calibration": cal_name,
                "primary_score": ev["primary_score"],
                "auc_pr": ev["auc_pr"],
                "recall_at_50": ev["recall_at_50"],
                "ece": ev["ece"],
                "brier": ev["brier"],
                "roc_auc": ev["roc_auc"],
                "log_loss": round(ll, 6),
                "obs_rate": round(float(np.mean(y_val)), 4),
                "mean_pred": round(float(np.mean(p_eval)), 4),
                "cal_intercept": round(inter, 3),
                "cal_slope": round(slope, 3),
            })

    # Prevalence sensitivity across plausible hidden test prevalences using full train models
    folds_full = make_grouped_oof_folds(feat_train, group_col="entity_patient_id", n_folds=5, seed=seed)
    oof_full = np.zeros(len(feat_train))
    for f in range(5):
        pf, _, _, _ = fit_and_predict_model("catboost", feat_train[folds_full != f], feat_train[folds_full == f], full_cols, seed=seed)
        oof_full[folds_full == f] = pf

    clean_test, _ = preprocess_dataframe(raw_test)
    dedup_test, _ = detect_same_stay_duplicates(clean_test)
    feat_test = engineer_features(dedup_test)
    raw_test_p, _, _, _ = fit_and_predict_model("catboost", feat_train, feat_test, full_cols, seed=seed)

    y_full = feat_train[TARGET].to_numpy().astype(int)
    rand_full_mask = feat_train["encounter_id"].isin(
        set(feat_train.sample(frac=1, random_state=seed).drop_duplicates("entity_patient_id")["encounter_id"])
    ).to_numpy()
    first_full_mask = feat_train["encounter_id"].isin(
        set(feat_train.sort_values(["discharge_date", "admit_date", "encounter_id"]).drop_duplicates("entity_patient_id", keep="first")["encounter_id"])
    ).to_numpy()

    test_cals = {
        "existing_index_prior_rand": apply_calibrator(fit_calibrator(oof_full, y_full, "intercept_prior", target_prior=float(feat_train.loc[rand_full_mask, TARGET].mean())), raw_test_p),
        "first_stay_prior_shift": apply_calibrator(fit_calibrator(oof_full, y_full, "intercept_prior", target_prior=float(feat_train.loc[first_full_mask, TARGET].mean())), raw_test_p),
        "prior_12pct_shift": apply_calibrator(fit_calibrator(oof_full, y_full, "intercept_prior", target_prior=0.12), raw_test_p),
        "unshifted_catboost_raw": raw_test_p,
        "multistay_oof_platt": apply_calibrator(fit_calibrator(oof_full, y_full, "sigmoid"), raw_test_p),
        "first_stay_oof_platt": apply_calibrator(fit_calibrator(oof_full[first_full_mask], y_full[first_full_mask], "sigmoid"), raw_test_p),
    }
    plausible_prevs = [0.065, 0.076, 0.100, 0.115, 0.120, 0.130, 0.135]
    sensitivity: list[dict[str, Any]] = []
    for cname, parr in test_cals.items():
        m_p = float(np.mean(parr))
        row_s: dict[str, Any] = {
            "calibration": cname,
            "test_mean_pred": round(m_p, 4),
            "test_p10": round(float(np.quantile(parr, 0.10)), 4),
            "test_median": round(float(np.median(parr)), 4),
            "test_p90": round(float(np.quantile(parr, 0.90)), 4),
            "abs_gap_by_assumed_prev": {},
        }
        for pi in plausible_prevs:
            gap = abs(m_p - pi)
            row_s["abs_gap_by_assumed_prev"][f"{pi:.3f}"] = {
                "mean_gap": round(gap, 4),
                "implied_primary_score_ece_penalty": round(min(gap / 0.10, 1.0) * 0.20, 4),
            }
        sensitivity.append(row_s)

    out = {
        "train_all_prior": round(float(np.mean(y_full)), 6),
        "train_first_stay_prior": round(float(feat_train.loc[first_full_mask, TARGET].mean()), 6),
        "train_random_stay_prior": round(float(feat_train.loc[rand_full_mask, TARGET].mean()), 6),
        "results": results,
        "test_prevalence_sensitivity": sensitivity,
    }
    with open(paths.reports_dir / "phase2_calibration.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    res = run_calibration_experiments()
    df = pd.DataFrame(res["results"])
    print(df[["split", "model", "calibration", "primary_score", "auc_pr", "recall_at_50", "ece", "brier", "roc_auc", "obs_rate", "mean_pred", "cal_slope"]].to_string(index=False))
