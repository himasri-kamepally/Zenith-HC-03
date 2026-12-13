"""Modular, leak-free ML experimentation framework for Phase 1+."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.calibration import CalibratedClassifierCV
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FORBIDDEN_LEAKAGE_COLUMNS = frozenset({
    "readmitted_30d",
    "readmission_type",
    "unplanned_30d",
    "encounter_id",
    "patient_id",
    "entity_patient_id",
})


class ExperimentConfigError(ValueError):
    pass


def assert_no_leakage_features(feature_cols: list[str]) -> None:
    """Fail fast if any target, post-discharge, or identifier column is in feature_cols."""
    bad = sorted(set(feature_cols).intersection(FORBIDDEN_LEAKAGE_COLUMNS))
    if bad:
        raise ExperimentConfigError(f"Leakage risk: forbidden columns in feature set: {bad}")


@dataclass
class ExperimentSpec:
    name: str
    model_family: str  # 'logreg', 'lightgbm', 'catboost', 'xgboost', 'hist_gb'
    feature_cols: list[str]
    seed: int = 42
    calibration_method: str | None = None  # None, 'sigmoid', 'isotonic'
    model_params: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        assert_no_leakage_features(self.feature_cols)


def build_estimator(spec: ExperimentSpec) -> BaseEstimator:
    """Factory for supported model families; raises clear error if optional booster not installed."""
    if spec.model_family == "logreg":
        base = Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=1000, random_state=spec.seed, **spec.model_params)),
        ])
    elif spec.model_family == "hist_gb":
        from sklearn.ensemble import HistGradientBoostingClassifier

        base = HistGradientBoostingClassifier(random_state=spec.seed, **spec.model_params)
    elif spec.model_family == "lightgbm":
        import lightgbm as lgb  # type: ignore

        base = lgb.LGBMClassifier(random_state=spec.seed, **spec.model_params)
    elif spec.model_family == "catboost":
        from catboost import CatBoostClassifier  # type: ignore

        base = CatBoostClassifier(random_seed=spec.seed, verbose=0, **spec.model_params)
    elif spec.model_family == "xgboost":
        import xgboost as xgb  # type: ignore

        base = xgb.XGBClassifier(random_state=spec.seed, eval_metric="logloss", **spec.model_params)
    else:
        raise ExperimentConfigError(f"Unsupported model_family: {spec.model_family}")

    if spec.calibration_method in ("sigmoid", "isotonic"):
        return CalibratedClassifierCV(base, method=spec.calibration_method, cv=3)
    return base
