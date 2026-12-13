"""Phase 2 advanced probability calibration experiments (leakage-free)."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression as SkLogReg
from sklearn.metrics import log_loss

from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.features import engineer_features, get_feature_columns
from h3_readmission.modeling import TARGET, _get_official_evaluate, evaluate_predictions, fit_and_predict_model
from h3_readmission.preprocessing import preprocess_dataframe
from h3_readmission.validation import make_grouped_oof_folds, make_rolling_temporal_splits, make_strict_temporal_holdout_split


def _logit(p: np.ndarray) -> np.ndarray:
    pc = np.clip(p, 1e-6, 1.0 - 1.0e-6)
    return np.log(pc / (1.0 - pc))


def _expit(z: np.ndarray) -> np.ndarray:
    return 1.0 / (1.0 + np.exp(-np.clip(z, -30.0, 30.0)))


def calibration_intercept_slope(y: np.ndarray, p: np.ndarray) -> tuple[float, float]:
    """Logistic calibration intercept (with slope=1) and slope."""
    z = _logit(p).reshape(-1, 1)
    lr = SkLogReg(C=1e6, max_iter=1000)
    lr.fit(z, y)
    slope = float(lr.coef_[0, 0])
    intercept = float(lr.intercept_[0])
    return intercept, slope


def fit_calibrator(oof_p: np.ndarray, y: np.ndarray, method: str, target_prior: float | None = None) -> tuple[str, Any]:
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


def apply_calibrator(cal_obj: tuple[str, Any], p: np.ndarray) -> np.ndarray:
    kind, obj = cal_obj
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


def run_calibration_experiments(paths: ProjectPaths | None = None, seed: int = 42) -> dict[str, Any]:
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

    # Index-stay mask inside fit_df (1 random stay per entity_patient_id, estimated purely on fit_df!)
    fit_idx_eids = set(fit_df.sample(frac=1, random_state=seed).drop_duplicates("entity_patient_id")["encounter_id"])
    idx_mask = fit_df["encounter_id"].isin(fit_idx_eids).to_numpy()
    fit_idx_prior = float(fit_df.loc[idx_mask, TARGET].mean())

    folds = make_grouped_oof_folds(fit_df, group_col="entity_patient_id", n_folds=5, seed=seed)
    y_fit = fit_df[TARGET].to_numpy().astype(int)
    y_dev = dev_df[TARGET].to_numpy().astype(int)

    results: list[dict[str, Any]] = []
    for m_name in ["improved_logreg", "catboost", "lightgbm", "random_forest"]:
        # Compute 5-fold OOF on fit_df ONCE
        oof_p = np.zeros(len(fit_df))
        for f in range(5):
            p_f, _, _, _ = fit_and_predict_model(m_name, fit_df[folds != f], fit_df[folds == f], full_cols, seed=seed)
            oof_p[folds == f] = p_f
        raw_dev_p, _, _, _ = fit_and_predict_model(m_name, fit_df, dev_df, full_cols, seed=seed)

        methods = [
            ("uncalibrated", None),
            ("intercept_index_prior", fit_calibrator(oof_p, y_fit, "intercept_prior", target_prior=fit_idx_prior)),
            ("multistay_oof_sigmoid", fit_calibrator(oof_p, y_fit, "sigmoid")),
            ("multistay_oof_isotonic", fit_calibrator(oof_p, y_fit, "isotonic")),
            ("multistay_oof_beta", fit_calibrator(oof_p, y_fit, "beta")),
            ("index_oof_sigmoid", fit_calibrator(oof_p[idx_mask], y_fit[idx_mask], "sigmoid")),
            ("index_oof_isotonic", fit_calibrator(oof_p[idx_mask], y_fit[idx_mask], "isotonic")),
            ("index_oof_beta", fit_calibrator(oof_p[idx_mask], y_fit[idx_mask], "beta")),
        ]
        for cal_name, cal_obj in methods:
            p_eval = raw_dev_p if cal_obj is None else apply_calibrator(cal_obj, raw_dev_p)
            ev = evaluate_predictions(dev_df, p_eval, labels, official_evaluate)
            ll = float(log_loss(y_dev, np.clip(p_eval, 1e-6, 1.0 - 1e-6)))
            inter, slope = calibration_intercept_slope(y_dev, p_eval)
            ece_75 = ev["subgroups"]["age_band"].get("75+", {}).get("ece")
            results.append({
                "model": m_name,
                "calibration": cal_name,
                "primary_score": ev["primary_score"],
                "auc_pr": ev["auc_pr"],
                "recall_at_50": ev["recall_at_50"],
                "ece": ev["ece"],
                "brier": ev["brier"],
                "log_loss": round(ll, 6),
                "mean_pred": round(float(np.mean(p_eval)), 4),
                "obs_rate": round(float(np.mean(y_dev)), 4),
                "cal_intercept": round(inter, 3),
                "cal_slope": round(slope, 3),
                "ece_75plus": ece_75,
            })

    out = {"fit_index_prior": round(fit_idx_prior, 6), "results": results}
    with open(paths.reports_dir / "phase2_calibration.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    res = run_calibration_experiments()
    df = pd.DataFrame(res["results"])
    print(df.to_string(index=False))
