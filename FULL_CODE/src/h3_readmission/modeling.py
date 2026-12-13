"""Phase 1 candidate model training, benchmarking, serialization, and offline inference."""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, OrdinalEncoder, StandardScaler

from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.experiment_framework import assert_no_leakage_features
from h3_readmission.features import BASELINE_NUM_FEATURES, CATEGORICAL_FEATURES, engineer_features, get_feature_columns
from h3_readmission.preprocessing import preprocess_dataframe
from h3_readmission.validation import (
    make_grouped_oof_folds,
    make_organizer_temporal_split,
    make_rolling_temporal_splits,
    make_strict_temporal_holdout_split,
)

TARGET = "unplanned_30d"


def _get_official_evaluate(paths: ProjectPaths):
    pack_dir = str(paths.pack_dir)
    if pack_dir not in sys.path:
        sys.path.insert(0, pack_dir)
    import evaluate as official_evaluate  # type: ignore

    return official_evaluate


def compute_precision_at_50_weekly(df_eval: pd.DataFrame, scores: np.ndarray, official_evaluate) -> float:
    tmp = df_eval[["discharge_week_start", TARGET]].copy()
    tmp["risk_score"] = scores
    sel = official_evaluate.weekly_selection(tmp)
    precs = []
    for _, g in tmp.groupby("discharge_week_start", sort=True):
        w = sel.loc[g.index]
        denom = float(w.sum())
        if denom > 0:
            precs.append(float((w * g[TARGET]).sum() / denom))
    return float(np.mean(precs)) if precs else float("nan")


def build_candidate_model(
    model_name: str,
    feature_cols: list[str],
    seed: int = 42,
    class_weight: str | None = None,
) -> tuple[Any, dict[str, Any]]:
    """Build an unfitted model pipeline or native-categorical wrapper."""
    assert_no_leakage_features(feature_cols)
    cat_cols = [c for c in feature_cols if c in CATEGORICAL_FEATURES]
    num_cols = [c for c in feature_cols if c not in CATEGORICAL_FEATURES]

    if model_name == "official_baseline_logreg":
        prep = ColumnTransformer([
            ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
        ])
        clf = LogisticRegression(C=1.0, max_iter=1000, random_state=seed)
        return Pipeline([("prep", prep), ("clf", clf)]), {"C": 1.0, "features": "9_baseline_num"}

    if model_name == "improved_logreg":
        prep = ColumnTransformer([
            ("num", Pipeline([("imp", SimpleImputer(strategy="median")), ("sc", StandardScaler())]), num_cols),
            ("cat", Pipeline([
                ("imp", SimpleImputer(strategy="constant", fill_value="MISSING")),
                ("ohe", OneHotEncoder(handle_unknown="ignore", min_frequency=10, sparse_output=False)),
            ]), cat_cols),
        ])
        clf = LogisticRegression(C=0.2, max_iter=1000, class_weight=class_weight, random_state=seed)
        return Pipeline([("prep", prep), ("clf", clf)]), {"C": 0.2, "class_weight": class_weight}

    if model_name == "random_forest":
        prep = ColumnTransformer([
            ("num", SimpleImputer(strategy="median"), num_cols),
            ("cat", Pipeline([
                ("imp", SimpleImputer(strategy="constant", fill_value="MISSING")),
                ("ohe", OneHotEncoder(handle_unknown="ignore", min_frequency=15, sparse_output=False)),
            ]), cat_cols),
        ])
        clf = RandomForestClassifier(
            n_estimators=300, max_depth=12, min_samples_leaf=20, n_jobs=-1,
            class_weight=class_weight, random_state=seed,
        )
        return Pipeline([("prep", prep), ("clf", clf)]), {"n_estimators": 300, "max_depth": 12, "min_samples_leaf": 20}

    if model_name == "hist_gb":
        prep = ColumnTransformer([
            ("num", "passthrough", num_cols),
            ("cat", Pipeline([
                ("imp", SimpleImputer(strategy="constant", fill_value="MISSING")),
                ("ord", OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1, encoded_missing_value=-2)),
            ]), cat_cols),
        ])
        cat_idx = list(range(len(num_cols), len(num_cols) + len(cat_cols)))
        clf = HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.04, max_leaf_nodes=31, min_samples_leaf=40,
            l2_regularization=1.0, categorical_features=cat_idx if cat_idx else None,
            random_state=seed,
        )
        return Pipeline([("prep", prep), ("clf", clf)]), {"max_iter": 300, "lr": 0.04, "max_leaf_nodes": 31}

    if model_name in ("lightgbm", "xgboost", "catboost"):
        return NativeBoosterWrapper(model_name=model_name, num_cols=num_cols, cat_cols=cat_cols, seed=seed, class_weight=class_weight), {
            "model_name": model_name, "seed": seed, "class_weight": class_weight,
        }

    raise ValueError(f"Unknown model_name: {model_name}")


class NativeBoosterWrapper:
    """Unified sklearn-like wrapper for LightGBM, XGBoost, and CatBoost with native categorical handling."""

    def __init__(self, model_name: str, num_cols: list[str], cat_cols: list[str], seed: int = 42, class_weight: str | None = None) -> None:
        self.model_name = model_name
        self.num_cols = num_cols
        self.cat_cols = cat_cols
        self.feature_cols = num_cols + cat_cols
        self.seed = seed
        self.class_weight = class_weight
        self.cat_categories_: dict[str, list[str]] = {}
        self.model: Any = None

    def _prepare_X(self, df: pd.DataFrame, fit: bool = False) -> pd.DataFrame:
        X = df[self.feature_cols].copy()
        for c in self.num_cols:
            X[c] = pd.to_numeric(X[c], errors="coerce").astype(float)
        for c in self.cat_cols:
            s = X[c].fillna("MISSING").astype(str)
            if fit:
                cats = sorted(s.unique().tolist())
                if "MISSING" not in cats:
                    cats.append("MISSING")
                self.cat_categories_[c] = cats
            if self.model_name == "catboost":
                X[c] = s
            else:
                cats = self.cat_categories_[c]
                X[c] = pd.Categorical(s.where(s.isin(cats), "MISSING"), categories=cats)
        return X

    def fit(self, df: pd.DataFrame, y: np.ndarray) -> "NativeBoosterWrapper":
        X = self._prepare_X(df, fit=True)
        pos_weight = float((len(y) - y.sum()) / max(y.sum(), 1)) if self.class_weight == "balanced" else 1.0

        if self.model_name == "lightgbm":
            import lightgbm as lgb

            self.model = lgb.LGBMClassifier(
                n_estimators=400, learning_rate=0.03, num_leaves=31, min_child_samples=40,
                subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=2.0,
                scale_pos_weight=pos_weight, random_state=self.seed, n_jobs=-1, verbose=-1,
            )
            self.model.fit(X, y)
        elif self.model_name == "xgboost":
            import xgboost as xgb

            self.model = xgb.XGBClassifier(
                n_estimators=400, learning_rate=0.03, max_depth=5, min_child_weight=20,
                subsample=0.8, colsample_bytree=0.8, reg_lambda=2.0,
                scale_pos_weight=pos_weight, enable_categorical=True, tree_method="hist",
                eval_metric="logloss", random_state=self.seed, n_jobs=-1,
            )
            self.model.fit(X, y)
        elif self.model_name == "catboost":
            from catboost import CatBoostClassifier

            self.model = CatBoostClassifier(
                iterations=500, learning_rate=0.04, depth=6, l2_leaf_reg=5.0,
                scale_pos_weight=pos_weight, random_seed=self.seed, verbose=0, thread_count=-1,
            )
            self.model.fit(X, y, cat_features=self.cat_cols)
        return self

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        X = self._prepare_X(df, fit=False)
        return self.model.predict_proba(X)


def fit_and_predict_model(model_name: str, fit_df: pd.DataFrame, eval_df: pd.DataFrame, feature_cols: list[str], seed: int = 42, class_weight: str | None = None) -> tuple[np.ndarray, float, float, Any]:
    model, _ = build_candidate_model(model_name, feature_cols, seed=seed, class_weight=class_weight)
    t0 = time.perf_counter()
    y_fit = fit_df[TARGET].to_numpy().astype(int)
    if isinstance(model, NativeBoosterWrapper):
        model.fit(fit_df, y_fit)
        t_train = time.perf_counter() - t0
        t1 = time.perf_counter()
        probs = model.predict_proba(eval_df)[:, 1]
        t_inf = time.perf_counter() - t1
    else:
        model.fit(fit_df[feature_cols], y_fit)
        t_train = time.perf_counter() - t0
        t1 = time.perf_counter()
        probs = model.predict_proba(eval_df[feature_cols])[:, 1]
        t_inf = time.perf_counter() - t1
    return np.clip(probs, 0.0, 1.0), t_train, t_inf, model


def evaluate_predictions(eval_df: pd.DataFrame, probs: np.ndarray, labels_df: pd.DataFrame, official_evaluate) -> dict[str, Any]:
    sub = pd.DataFrame({"encounter_id": eval_df["encounter_id"], "risk_score": np.round(probs, 6)})
    truth = labels_df[labels_df["encounter_id"].isin(eval_df["encounter_id"])]
    rep = official_evaluate.score(sub, truth)
    p50 = compute_precision_at_50_weekly(eval_df, probs, official_evaluate)
    return {
        "primary_score": rep["primary_score"],
        "auc_pr": rep["auc_pr"],
        "recall_at_50": rep["recall_at_50_weekly_mean"],
        "ece": rep["ece_10bin"],
        "calibration_component": rep["calibration_component"],
        "roc_auc": rep["auc_roc_informational"],
        "brier": rep["brier_informational"],
        "precision_at_50_weekly": round(p50, 6),
        "n_scored": rep["n_scored"],
        "n_weeks": rep["n_weeks"],
        "subgroups": rep["subgroups"],
        "weekly": rep["weekly"],
    }


def run_benchmark_suite(paths: ProjectPaths | None = None, seed: int = 42) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    models_dir = paths.project_root / "models" / "phase1"
    models_dir.mkdir(parents=True, exist_ok=True)

    official_evaluate = _get_official_evaluate(paths)
    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})

    clean_train, _ = preprocess_dataframe(raw_train)
    dedup_train, _ = detect_same_stay_duplicates(clean_train)
    feat_train = engineer_features(dedup_train)

    full_features = get_feature_columns()
    candidates = [
        ("official_baseline_logreg", BASELINE_NUM_FEATURES, None),
        ("improved_logreg", full_features, None),
        ("hist_gb", full_features, None),
        ("random_forest", full_features, None),
        ("catboost", full_features, None),
        ("lightgbm", full_features, None),
        ("xgboost", full_features, None),
    ]

    # Define the 3 primary development cohorts (protected_holdout is SEALED!)
    org_split = make_organizer_temporal_split(feat_train)
    strict_split = make_strict_temporal_holdout_split(feat_train, seed=seed)
    folds = make_grouped_oof_folds(feat_train, group_col="entity_patient_id", n_folds=5, seed=7)

    leaderboard: list[dict[str, Any]] = []

    for model_name, fcols, cw in candidates:
        print(f"Benchmarking {model_name} ({len(fcols)} features)...")
        # 1. Entity-grouped 5-fold OOF
        oof_probs = np.zeros(len(feat_train))
        t_oof_train = 0.0
        for f in range(5):
            p_f, dt_tr, _, _ = fit_and_predict_model(
                model_name, feat_train[folds != f], feat_train[folds == f], fcols, seed=seed, class_weight=cw
            )
            oof_probs[folds == f] = p_f
            t_oof_train += dt_tr
        oof_metrics = evaluate_predictions(feat_train, oof_probs, labels, official_evaluate)

        # 2. Organizer test-like temporal validation
        org_probs, _, _, _ = fit_and_predict_model(model_name, org_split.fit_df, org_split.val_df, fcols, seed=seed, class_weight=cw)
        org_metrics = evaluate_predictions(org_split.val_df, org_probs, labels, official_evaluate)

        # 3. Strict entity-separated temporal dev_val (and save serialized artifact)
        dev_probs, dt_train, dt_inf, trained_model = fit_and_predict_model(
            model_name, strict_split.fit_df, strict_split.val_df, fcols, seed=seed, class_weight=cw
        )
        dev_metrics = evaluate_predictions(strict_split.val_df, dev_probs, labels, official_evaluate)

        artifact_path = models_dir / f"{model_name}.joblib"
        joblib.dump({"model": trained_model, "feature_cols": fcols, "model_name": model_name, "seed": seed}, artifact_path)
        size_kb = round(artifact_path.stat().st_size / 1024.0, 1)

        leaderboard.append({
            "model_name": model_name,
            "n_features": len(fcols),
            "seed": seed,
            "strict_fit_train_sec": round(dt_train, 3),
            "strict_dev_inf_ms": round(dt_inf * 1000.0, 2),
            "artifact_size_kb": size_kb,
            "oof_primary": oof_metrics["primary_score"],
            "oof_auc_pr": oof_metrics["auc_pr"],
            "oof_recall50": oof_metrics["recall_at_50"],
            "oof_ece": oof_metrics["ece"],
            "oof_roc_auc": oof_metrics["roc_auc"],
            "org_val_primary": org_metrics["primary_score"],
            "org_val_auc_pr": org_metrics["auc_pr"],
            "org_val_recall50": org_metrics["recall_at_50"],
            "org_val_ece": org_metrics["ece"],
            "org_val_roc_auc": org_metrics["roc_auc"],
            "strict_dev_primary": dev_metrics["primary_score"],
            "strict_dev_auc_pr": dev_metrics["auc_pr"],
            "strict_dev_recall50": dev_metrics["recall_at_50"],
            "strict_dev_ece": dev_metrics["ece"],
            "strict_dev_roc_auc": dev_metrics["roc_auc"],
            "strict_dev_brier": dev_metrics["brier"],
            "strict_dev_precision50": dev_metrics["precision_at_50_weekly"],
        })

    # Rolling temporal stability for top models + baseline
    rolling_splits = make_rolling_temporal_splits(feat_train, seed=seed)
    rolling_results: list[dict[str, Any]] = []
    for m_name, fcols in [("official_baseline_logreg", BASELINE_NUM_FEATURES), ("improved_logreg", full_features), ("catboost", full_features), ("lightgbm", full_features), ("xgboost", full_features)]:
        for rsp in rolling_splits:
            p_r, _, _, _ = fit_and_predict_model(m_name, rsp.fit_df, rsp.val_df, fcols, seed=seed)
            m_r = evaluate_predictions(rsp.val_df, p_r, labels, official_evaluate)
            rolling_results.append({
                "window": rsp.name,
                "model_name": m_name,
                "n_val": len(rsp.val_df),
                "primary_score": m_r["primary_score"],
                "auc_pr": m_r["auc_pr"],
                "recall_at_50": m_r["recall_at_50"],
                "ece": m_r["ece"],
                "roc_auc": m_r["roc_auc"],
            })

    out = {"leaderboard": leaderboard, "rolling_temporal": rolling_results}
    with open(paths.reports_dir / "phase1_leaderboard.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    res = run_benchmark_suite()
    df_lb = pd.DataFrame(res["leaderboard"])
    print(df_lb[["model_name", "oof_primary", "org_val_primary", "strict_dev_primary", "strict_dev_auc_pr", "strict_dev_recall50", "strict_dev_ece", "strict_dev_roc_auc"]].to_string(index=False))
