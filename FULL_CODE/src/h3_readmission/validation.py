"""Validation splits and leakage-prevention framework for H3."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.preprocessing import preprocess_dataframe


@dataclass(frozen=True)
class TemporalSplit:
    name: str
    fit_df: pd.DataFrame
    val_df: pd.DataFrame
    holdout_df: pd.DataFrame | None = None


def make_grouped_oof_folds(
    df: pd.DataFrame,
    group_col: str = "entity_patient_id",
    n_folds: int = 5,
    seed: int = 7,
) -> np.ndarray:
    """Assign deterministic group-based fold indices [0, n_folds)."""
    rng = np.random.default_rng(seed)
    groups = df[group_col].unique()
    fold_map = dict(zip(groups, rng.integers(0, n_folds, size=len(groups))))
    return df[group_col].map(fold_map).to_numpy()


def make_organizer_temporal_split(
    train_df: pd.DataFrame,
    cutoff_date: str = "2024-12-02",
    seed: int = 0,
) -> TemporalSplit:
    """Reproduce the organizer-recommended last-6-month test-like split."""
    val = (
        train_df[train_df["discharge_date"] >= cutoff_date]
        .sample(frac=1, random_state=seed)
        .drop_duplicates("patient_id")
        .sort_values("discharge_date")
        .reset_index(drop=True)
    )
    fit = (
        train_df[
            (train_df["discharge_date"] < cutoff_date)
            & (~train_df["patient_id"].isin(val["patient_id"]))
        ]
        .reset_index(drop=True)
    )
    return TemporalSplit(name="organizer_temporal_6m", fit_df=fit, val_df=val)


def make_strict_temporal_holdout_split(
    dedup_train_df: pd.DataFrame,
    val_start: str = "2024-12-02",
    holdout_start: str = "2025-03-03",
    outcome_window_days: int = 30,
    seed: int = 42,
) -> TemporalSplit:
    """Entity-separated temporal split with 30-day outcome availability buffer and protected holdout.

    - Holdout: discharge_date >= holdout_start (13 weeks), 1 random encounter per entity_patient_id
    - Dev Val: val_start <= discharge_date < holdout_start (13 weeks), 1 random encounter per entity_patient_id
      (excluding any entity_patient_id in Holdout)
    - Fit: discharge_date <= (val_start - 30 days) so all 30-day readmission labels are mature at val_start,
      excluding any entity_patient_id in Dev Val or Holdout.
    """
    val_start_dt = pd.to_datetime(val_start)
    fit_end_str = (val_start_dt - pd.Timedelta(days=outcome_window_days)).strftime("%Y-%m-%d")

    holdout = (
        dedup_train_df[dedup_train_df["discharge_date"] >= holdout_start]
        .sample(frac=1, random_state=seed)
        .drop_duplicates("entity_patient_id")
        .sort_values("discharge_date")
        .reset_index(drop=True)
    )
    holdout_entities = set(holdout["entity_patient_id"])

    val = (
        dedup_train_df[
            (dedup_train_df["discharge_date"] >= val_start)
            & (dedup_train_df["discharge_date"] < holdout_start)
            & (~dedup_train_df["entity_patient_id"].isin(holdout_entities))
        ]
        .sample(frac=1, random_state=seed + 1)
        .drop_duplicates("entity_patient_id")
        .sort_values("discharge_date")
        .reset_index(drop=True)
    )
    val_entities = set(val["entity_patient_id"])

    excluded_entities = holdout_entities | val_entities
    fit = (
        dedup_train_df[
            (dedup_train_df["discharge_date"] <= fit_end_str)
            & (~dedup_train_df["entity_patient_id"].isin(excluded_entities))
        ]
        .reset_index(drop=True)
    )
    return TemporalSplit(name="strict_entity_temporal_with_holdout", fit_df=fit, val_df=val, holdout_df=holdout)


def make_rolling_temporal_splits(
    dedup_train_df: pd.DataFrame,
    holdout_start: str = "2025-03-03",
    outcome_window_days: int = 30,
    seed: int = 42,
) -> list[TemporalSplit]:
    """Create 3 rolling prospective temporal dev splits strictly before holdout_start.

    Each split respects the 30-day outcome buffer and entity_patient_id separation.
    """
    windows = [
        ("rolling_w1_sep24", "2024-09-02", "2024-11-02"),
        ("rolling_w2_nov24", "2024-11-04", "2025-01-04"),
        ("rolling_w3_jan25", "2025-01-06", holdout_start),
    ]
    splits: list[TemporalSplit] = []
    for idx, (wname, val_start, val_end) in enumerate(windows):
        fit_end = (pd.to_datetime(val_start) - pd.Timedelta(days=outcome_window_days)).strftime("%Y-%m-%d")
        val = (
            dedup_train_df[
                (dedup_train_df["discharge_date"] >= val_start)
                & (dedup_train_df["discharge_date"] < val_end)
            ]
            .sample(frac=1, random_state=seed + idx)
            .drop_duplicates("entity_patient_id")
            .sort_values("discharge_date")
            .reset_index(drop=True)
        )
        val_entities = set(val["entity_patient_id"])
        fit = (
            dedup_train_df[
                (dedup_train_df["discharge_date"] <= fit_end)
                & (~dedup_train_df["entity_patient_id"].isin(val_entities))
            ]
            .reset_index(drop=True)
        )
        splits.append(TemporalSplit(name=wname, fit_df=fit, val_df=val))
    return splits


def _split_stats(df: pd.DataFrame, name: str) -> dict[str, Any]:
    disch = pd.to_datetime(df["discharge_date"])
    wk = (disch - pd.to_timedelta(disch.dt.dayofweek, unit="D")).dt.strftime("%Y-%m-%d")
    wk_sizes = df.groupby(wk).size()
    out: dict[str, Any] = {
        "split": name,
        "n_encounters": int(len(df)),
        "n_patient_ids": int(df["patient_id"].nunique()),
        "n_entity_patient_ids": int(df["entity_patient_id"].nunique()) if "entity_patient_id" in df.columns else None,
        "date_range": [str(df["discharge_date"].min()), str(df["discharge_date"].max())],
        "n_weeks": int(wk_sizes.shape[0]),
        "weekly_size_min_max_mean": [int(wk_sizes.min()), int(wk_sizes.max()), round(float(wk_sizes.mean()), 1)],
    }
    if "unplanned_30d" in df.columns:
        out["unplanned_30d_rate"] = round(float(df["unplanned_30d"].mean()), 4)
        out["n_unplanned"] = int(df["unplanned_30d"].sum())
    return out


def summarize_validation_splits(paths: ProjectPaths | None = None) -> dict[str, Any]:
    paths = paths or get_paths()
    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    clean_train, _ = preprocess_dataframe(raw_train)
    dedup_train, _ = detect_same_stay_duplicates(clean_train)

    org_split = make_organizer_temporal_split(dedup_train)
    strict_split = make_strict_temporal_holdout_split(dedup_train)

    summary = {
        "full_train": _split_stats(dedup_train, "full_train"),
        "organizer_temporal_6m": {
            "fit": _split_stats(org_split.fit_df, "organizer_fit"),
            "val": _split_stats(org_split.val_df, "organizer_val"),
            "entity_overlap_count": len(
                set(org_split.fit_df["entity_patient_id"]).intersection(set(org_split.val_df["entity_patient_id"]))
            ),
        },
        "strict_entity_temporal_with_holdout": {
            "fit": _split_stats(strict_split.fit_df, "strict_fit"),
            "dev_val": _split_stats(strict_split.val_df, "strict_dev_val"),
            "protected_holdout": _split_stats(strict_split.holdout_df, "strict_protected_holdout"),
            "entity_overlap_fit_val": len(
                set(strict_split.fit_df["entity_patient_id"]).intersection(set(strict_split.val_df["entity_patient_id"]))
            ),
            "entity_overlap_fit_holdout": len(
                set(strict_split.fit_df["entity_patient_id"]).intersection(set(strict_split.holdout_df["entity_patient_id"]))
            ),
            "entity_overlap_val_holdout": len(
                set(strict_split.val_df["entity_patient_id"]).intersection(set(strict_split.holdout_df["entity_patient_id"]))
            ),
        },
    }
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    with open(paths.reports_dir / "validation_splits_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


if __name__ == "__main__":
    print(json.dumps(summarize_validation_splits(), indent=2))
