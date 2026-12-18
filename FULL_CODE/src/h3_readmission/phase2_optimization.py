"""Phase 2 controlled hyperparameter optimization, feature refinement, and ensemble research."""

from __future__ import annotations

import json
import time
from typing import Any

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.features import CATEGORICAL_FEATURES, engineer_features, get_feature_columns
from h3_readmission.modeling import TARGET, _get_official_evaluate, evaluate_predictions
from h3_readmission.phase2_calibration import apply_calibrator, fit_calibrator
from h3_readmission.preprocessing import preprocess_dataframe
from h3_readmission.validation import (
    make_grouped_oof_folds,
    make_rolling_temporal_splits,
    make_strict_temporal_holdout_split,
)


def _fit_predict_custom(
    family: str,
    params: dict[str, Any],
    fit_df: pd.DataFrame,
    eval_df: pd.DataFrame,
    feature_cols: list[str],
    seed: int = 42,
) -> tuple[np.ndarray, float]:
    cat_cols = [c for c in feature_cols if c in CATEGORICAL_FEATURES]
    num_cols = [c for c in feature_cols if c not in CATEGORICAL_FEATURES]
    y_fit = fit_df[TARGET].to_numpy().astype(int)
    t0 = time.perf_counter()

    if family == "logreg":
        prep = ColumnTransformer([
            ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
            ("cat", Pipeline([
                ("imp", SimpleImputer(strategy="constant", fill_value="MISSING")),
                ("ohe", OneHotEncoder(handle_unknown="ignore", min_frequency=10, sparse_output=False)),
            ]), cat_cols),
        ])
        clf = LogisticRegression(C=params["C"], max_iter=1000, random_state=seed)
        pipe = Pipeline([("prep", prep), ("clf", clf)])
        pipe.fit(fit_df[feature_cols], y_fit)
        p = pipe.predict_proba(eval_df[feature_cols])[:, 1]
    elif family == "random_forest":
        prep = ColumnTransformer([
            ("num", SimpleImputer(strategy="median"), num_cols),
            ("cat", Pipeline([
                ("imp", SimpleImputer(strategy="constant", fill_value="MISSING")),
                ("ohe", OneHotEncoder(handle_unknown="ignore", min_frequency=15, sparse_output=False)),
            ]), cat_cols),
        ])
        clf = RandomForestClassifier(n_jobs=-1, random_state=seed, **params)
        pipe = Pipeline([("prep", prep), ("clf", clf)])
        pipe.fit(fit_df[feature_cols], y_fit)
        p = pipe.predict_proba(eval_df[feature_cols])[:, 1]
    else:
        X_tr = fit_df[feature_cols].copy()
        X_ev = eval_df[feature_cols].copy()
        for c in num_cols:
            X_tr[c] = pd.to_numeric(X_tr[c], errors="coerce").astype(float)
            X_ev[c] = pd.to_numeric(X_ev[c], errors="coerce").astype(float)
        for c in cat_cols:
            s_tr = X_tr[c].fillna("MISSING").astype(str)
            s_ev = X_ev[c].fillna("MISSING").astype(str)
            if family == "catboost":
                X_tr[c] = s_tr
                X_ev[c] = s_ev
            else:
                cats = sorted(set(s_tr.unique()).union({"MISSING"}))
                X_tr[c] = pd.Categorical(s_tr, categories=cats)
                X_ev[c] = pd.Categorical(s_ev.where(s_ev.isin(cats), "MISSING"), categories=cats)

        if family == "catboost":
            from catboost import CatBoostClassifier

            m = CatBoostClassifier(random_seed=seed, verbose=0, thread_count=-1, **params)
            m.fit(X_tr, y_fit, cat_features=cat_cols)
            p = m.predict_proba(X_ev)[:, 1]
        elif family == "lightgbm":
            import lightgbm as lgb

            m = lgb.LGBMClassifier(random_state=seed, n_jobs=-1, verbose=-1, **params)
            m.fit(X_tr, y_fit)
            p = m.predict_proba(X_ev)[:, 1]
        else:
            raise ValueError(f"Unknown family: {family}")
    return np.clip(p, 0.0, 1.0), time.perf_counter() - t0


def run_optimization_and_ensembles(paths: ProjectPaths | None = None, seed: int = 42) -> dict[str, Any]:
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
    rolling = make_rolling_temporal_splits(feat_train, seed=seed)
    full_cols = get_feature_columns()

    configs = [
        ("logreg_C0.05", "logreg", {"C": 0.05}, full_cols),
        ("logreg_C0.1", "logreg", {"C": 0.1}, full_cols),
        ("logreg_C0.2", "logreg", {"C": 0.2}, full_cols),
        ("rf_d10_leaf30", "random_forest", {"n_estimators": 400, "max_depth": 10, "min_samples_leaf": 30}, full_cols),
        ("rf_d14_leaf20", "random_forest", {"n_estimators": 400, "max_depth": 14, "min_samples_leaf": 20}, full_cols),
        ("cb_d4_l2_10", "catboost", {"iterations": 700, "learning_rate": 0.03, "depth": 4, "l2_leaf_reg": 10.0}, full_cols),
        ("cb_d5_l2_8", "catboost", {"iterations": 600, "learning_rate": 0.03, "depth": 5, "l2_leaf_reg": 8.0}, full_cols),
        ("cb_d6_l2_5", "catboost", {"iterations": 500, "learning_rate": 0.04, "depth": 6, "l2_leaf_reg": 5.0}, full_cols),
        ("lgb_l15_mc60", "lightgbm", {"n_estimators": 400, "learning_rate": 0.03, "num_leaves": 15, "min_child_samples": 60, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 5.0}, full_cols),
        ("lgb_l23_mc80", "lightgbm", {"n_estimators": 500, "learning_rate": 0.02, "num_leaves": 23, "min_child_samples": 80, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 8.0}, full_cols),
        ("lgb_l31_mc40", "lightgbm", {"n_estimators": 400, "learning_rate": 0.03, "num_leaves": 31, "min_child_samples": 40, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 2.0}, full_cols),
        # Feature refinement check: removing age across all windows
        ("cb_d5_no_age", "catboost", {"iterations": 600, "learning_rate": 0.03, "depth": 5, "l2_leaf_reg": 8.0}, get_feature_columns(include_age=False)),
        ("lgb_l15_no_age", "lightgbm", {"n_estimators": 400, "learning_rate": 0.03, "num_leaves": 15, "min_child_samples": 60, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "reg_lambda": 5.0}, get_feature_columns(include_age=False)),
    ]

    tuning_results = []
    dev_preds: dict[str, np.ndarray] = {}
    for exp_name, fam, params, fcols in configs:
        p_dev, dt = _fit_predict_custom(fam, params, fit_df, dev_df, fcols, seed=seed)
        dev_preds[exp_name] = p_dev
        m_dev = evaluate_predictions(dev_df, p_dev, labels, official_evaluate)

        roll_scores = []
        for rsp in rolling:
            p_r, _ = _fit_predict_custom(fam, params, rsp.fit_df, rsp.val_df, fcols, seed=seed)
            m_r = evaluate_predictions(rsp.val_df, p_r, labels, official_evaluate)
            roll_scores.append(m_r["primary_score"])

        tuning_results.append({
            "config": exp_name,
            "family": fam,
            "n_features": len(fcols),
            "train_sec": round(dt, 2),
            "dev_primary": m_dev["primary_score"],
            "dev_auc_pr": m_dev["auc_pr"],
            "dev_recall50": m_dev["recall_at_50"],
            "dev_ece": m_dev["ece"],
            "dev_roc_auc": m_dev["roc_auc"],
            "rolling_mean_primary": round(float(np.mean(roll_scores)), 6),
            "rolling_min_primary": round(float(np.min(roll_scores)), 6),
        })

    # Pick best per family by dev_primary + rolling_mean_primary balance
    best_cb = "cb_d5_l2_8" if dev_preds["cb_d5_l2_8"].size else "cb_d6_l2_5"
    # Select actual best per family on rolling_mean_primary
    df_t = pd.DataFrame(tuning_results)
    best_cb = df_t[(df_t["family"] == "catboost") & (df_t["n_features"] == 95)].sort_values("rolling_mean_primary", ascending=False).iloc[0]["config"]
    best_lgb = df_t[(df_t["family"] == "lightgbm") & (df_t["n_features"] == 95)].sort_values("rolling_mean_primary", ascending=False).iloc[0]["config"]
    best_lr = df_t[df_t["family"] == "logreg"].sort_values("rolling_mean_primary", ascending=False).iloc[0]["config"]
    best_rf = df_t[df_t["family"] == "random_forest"].sort_values("rolling_mean_primary", ascending=False).iloc[0]["config"]

    # Ensemble comparisons (raw vs post-index-prior-intercept calibration vs pre-blend calibration)
    fit_idx_prior = float(fit_df.sample(frac=1, random_state=seed).drop_duplicates("entity_patient_id")[TARGET].mean())
    y_fit = fit_df[TARGET].to_numpy().astype(int)

    # Fit intercept_prior calibrator using fit_df OOF for best_cb, best_lgb, best_lr
    cfg_map = {c[0]: c for c in configs}
    folds = make_grouped_oof_folds(fit_df, group_col="entity_patient_id", n_folds=5, seed=seed)
    cal_dev_preds: dict[str, np.ndarray] = {}
    for cname in [best_cb, best_lgb, best_lr]:
        _, fam, params, fcols = cfg_map[cname]
        oof_p = np.zeros(len(fit_df))
        for f in range(5):
            pf, _ = _fit_predict_custom(fam, params, fit_df[folds != f], fit_df[folds == f], fcols, seed=seed)
            oof_p[folds == f] = pf
        cal_obj = fit_calibrator(oof_p, y_fit, "intercept_prior", target_prior=fit_idx_prior)
        cal_dev_preds[cname] = apply_calibrator(cal_obj, dev_preds[cname])

    ensembles = [
        ("single_" + best_cb + "_uncal", dev_preds[best_cb]),
        ("single_" + best_cb + "_cal", cal_dev_preds[best_cb]),
        ("single_" + best_lgb + "_uncal", dev_preds[best_lgb]),
        ("single_" + best_lgb + "_cal", cal_dev_preds[best_lgb]),
        ("single_" + best_lr + "_uncal", dev_preds[best_lr]),
        ("single_" + best_lr + "_cal", cal_dev_preds[best_lr]),
        ("blend_50cb_50lgb_uncal", 0.5 * dev_preds[best_cb] + 0.5 * dev_preds[best_lgb]),
        ("blend_50cb_50lgb_cal", 0.5 * cal_dev_preds[best_cb] + 0.5 * cal_dev_preds[best_lgb]),
        ("blend_40cb_30lgb_30lr_uncal", 0.4 * dev_preds[best_cb] + 0.3 * dev_preds[best_lgb] + 0.3 * dev_preds[best_lr]),
        ("blend_40cb_30lgb_30lr_cal", 0.4 * cal_dev_preds[best_cb] + 0.3 * cal_dev_preds[best_lgb] + 0.3 * cal_dev_preds[best_lr]),
        ("blend_60cb_40lr_cal", 0.6 * cal_dev_preds[best_cb] + 0.4 * cal_dev_preds[best_lr]),
    ]
    ens_results = []
    for ename, ep in ensembles:
        me = evaluate_predictions(dev_df, ep, labels, official_evaluate)
        ens_results.append({
            "ensemble": ename,
            "dev_primary": me["primary_score"],
            "dev_auc_pr": me["auc_pr"],
            "dev_recall50": me["recall_at_50"],
            "dev_ece": me["ece"],
            "dev_brier": me["brier"],
            "dev_roc_auc": me["roc_auc"],
        })

    out = {
        "best_per_family": {"catboost": best_cb, "lightgbm": best_lgb, "logreg": best_lr, "random_forest": best_rf},
        "tuning_results": tuning_results,
        "ensemble_results": ens_results,
    }
    with open(paths.reports_dir / "phase2_optimization.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    res = run_optimization_and_ensembles()
    print("=== TUNING RESULTS ===")
    print(pd.DataFrame(res["tuning_results"]).to_string(index=False))
    print("\n=== ENSEMBLE RESULTS ===")
    print(pd.DataFrame(res["ensemble_results"]).to_string(index=False))
