"""Reproduce the official baseline.py and evaluate.py results without modifying official files."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from h3_readmission.config import ProjectPaths, get_paths


def reproduce_baseline(paths: ProjectPaths | None = None) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)

    # Import official evaluator & baseline read-only
    pack_dir = str(paths.pack_dir)
    baseline_dir = str(paths.pack_dir / "baseline")
    if pack_dir not in sys.path:
        sys.path.insert(0, pack_dir)
    if baseline_dir not in sys.path:
        sys.path.insert(0, baseline_dir)

    import baseline as official_baseline  # type: ignore
    import evaluate as official_evaluate  # type: ignore

    train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})

    # 1. Grouped 5-fold OOF
    rng = np.random.default_rng(official_baseline.FOLD_RANDOM_STATE)
    pids = train["patient_id"].unique()
    fold_of = dict(zip(pids, rng.integers(0, official_baseline.N_FOLDS, size=len(pids))))
    folds = train["patient_id"].map(fold_of).to_numpy()
    oof = np.zeros(len(train))
    for f in range(official_baseline.N_FOLDS):
        m = official_baseline.Model().fit(train[folds != f])
        oof[folds == f] = m.predict(train[folds == f])
    oof_sub = pd.DataFrame({"encounter_id": train["encounter_id"], "risk_score": np.round(oof, 6)})
    oof_report = official_evaluate.score(oof_sub, labels)

    # 2. Organizer-recommended test-like validation
    val = train[train["discharge_date"] >= "2024-12-02"].sample(frac=1, random_state=0).drop_duplicates("patient_id")
    fit = train[(train["discharge_date"] < "2024-12-02") & (~train["patient_id"].isin(val["patient_id"]))]
    m_temp = official_baseline.Model().fit(fit)
    val_sub = pd.DataFrame({"encounter_id": val["encounter_id"], "risk_score": np.round(m_temp.predict(val), 6)})
    val_labels = labels[labels["encounter_id"].isin(val["encounter_id"])]
    val_report = official_evaluate.score(val_sub, val_labels)

    result = {
        "grouped_oof": {
            "primary_score": oof_report["primary_score"],
            "auc_pr": oof_report["auc_pr"],
            "recall_at_50_weekly_mean": oof_report["recall_at_50_weekly_mean"],
            "ece_10bin": oof_report["ece_10bin"],
            "auc_roc_informational": oof_report["auc_roc_informational"],
            "brier_informational": oof_report["brier_informational"],
            "n_scored": oof_report["n_scored"],
            "n_weeks": oof_report["n_weeks"],
            "prevalence_unplanned": oof_report["prevalence_unplanned"],
        },
        "organizer_test_like_val": {
            "primary_score": val_report["primary_score"],
            "auc_pr": val_report["auc_pr"],
            "recall_at_50_weekly_mean": val_report["recall_at_50_weekly_mean"],
            "ece_10bin": val_report["ece_10bin"],
            "auc_roc_informational": val_report["auc_roc_informational"],
            "brier_informational": val_report["brier_informational"],
            "n_scored": val_report["n_scored"],
            "n_weeks": val_report["n_weeks"],
            "prevalence_unplanned": val_report["prevalence_unplanned"],
        },
    }
    out_path = paths.reports_dir / "baseline_reproduction.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    return result


if __name__ == "__main__":
    print(json.dumps(reproduce_baseline(), indent=2))
