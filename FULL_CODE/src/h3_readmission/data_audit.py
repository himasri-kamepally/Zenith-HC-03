"""Comprehensive Exploratory Data Analysis (EDA) and Data Quality Audit for H3."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

from h3_readmission.config import ProjectPaths, get_paths

NUMERIC_COLS = [
    "age",
    "length_of_stay_days",
    "prior_admissions_6m",
    "prior_admissions_12m",
    "prior_ed_visits_12m",
    "days_since_last_discharge",
    "n_discharge_medications",
    "n_secondary_dx",
    "hb_g_dl",
    "creatinine_mg_dl",
    "sodium_mmol_l",
    "potassium_mmol_l",
    "albumin_g_dl",
    "hba1c_pct",
    "wbc_10e9_l",
]

LAB_COLS = [
    "hb_g_dl",
    "creatinine_mg_dl",
    "sodium_mmol_l",
    "potassium_mmol_l",
    "albumin_g_dl",
    "hba1c_pct",
    "wbc_10e9_l",
]

CATEGORICAL_COLS = [
    "sex",
    "payer_type",
    "admission_type",
    "department",
    "discharge_disposition",
    "followup_scheduled",
]

PLAUSIBLE_BOUNDS = {
    "age": (18, 105),
    "length_of_stay_days": (1, 180),
    "hb_g_dl": (3.0, 22.0),
    "creatinine_mg_dl": (0.2, 20.0),
    "sodium_mmol_l": (110.0, 175.0),
    "potassium_mmol_l": (1.8, 9.0),
    "albumin_g_dl": (1.0, 6.0),
    "hba1c_pct": (3.5, 20.0),
    "wbc_10e9_l": (0.2, 100.0),
}


def compute_psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    """Population Stability Index between two 1D numeric arrays."""
    e = expected[~np.isnan(expected)]
    a = actual[~np.isnan(actual)]
    if len(e) == 0 or len(a) == 0:
        return float("nan")
    quantiles = np.linspace(0, 1, bins + 1)
    edges = np.unique(np.quantile(e, quantiles))
    if len(edges) < 3:
        return 0.0
    edges[0] = -np.inf
    edges[-1] = np.inf
    e_counts, _ = np.histogram(e, bins=edges)
    a_counts, _ = np.histogram(a, bins=edges)
    e_pct = np.clip(e_counts / len(e), 1e-6, None)
    a_pct = np.clip(a_counts / len(a), 1e-6, None)
    return float(np.sum((a_pct - e_pct) * np.log(a_pct / e_pct)))


def run_data_audit(paths: ProjectPaths | None = None) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    paths.figures_dir.mkdir(parents=True, exist_ok=True)

    train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})
    test = pd.read_csv(paths.test_csv, dtype={"encounter_id": str, "patient_id": str})
    icd_ref = pd.read_csv(paths.icd10_csv)

    # 1. Basic dimensions & schema
    label_cols = ["readmitted_30d", "readmission_type", "unplanned_30d"]
    train_feature_cols = [c for c in train.columns if c not in label_cols]
    test_feature_cols = list(test.columns)

    # Alignment check
    merged_check = train[["encounter_id", "unplanned_30d", "readmitted_30d", "readmission_type"]].merge(
        labels, on="encounter_id", suffixes=("_train", "_labels")
    )
    label_alignment_ok = bool(
        len(merged_check) == len(train)
        and (merged_check["unplanned_30d_train"] == merged_check["unplanned_30d_labels"]).all()
        and (merged_check["readmitted_30d_train"] == merged_check["readmitted_30d_labels"]).all()
        and (merged_check["readmission_type_train"] == merged_check["readmission_type_labels"]).all()
    )

    patient_overlap = set(train["patient_id"]).intersection(set(test["patient_id"]))
    encounter_overlap = set(train["encounter_id"]).intersection(set(test["encounter_id"]))

    # 2. Label distribution
    readm_counts = train["readmission_type"].value_counts().to_dict()
    unplanned_rate = float(train["unplanned_30d"].mean())
    any_readm_rate = float(train["readmitted_30d"].mean())

    # 3. Missingness & informative missingness
    missing_summary = []
    for col in test_feature_cols:
        tr_miss = int(train[col].isna().sum())
        te_miss = int(test[col].isna().sum())
        row: dict[str, Any] = {
            "column": col,
            "train_missing": tr_miss,
            "train_missing_pct": round(100.0 * tr_miss / len(train), 2),
            "test_missing": te_miss,
            "test_missing_pct": round(100.0 * te_miss / len(test), 2),
        }
        if tr_miss > 0 and tr_miss < len(train):
            m = train[col].isna()
            rate_miss = float(train.loc[m, "unplanned_30d"].mean())
            rate_pres = float(train.loc[~m, "unplanned_30d"].mean())
            row["unplanned_rate_when_missing"] = round(rate_miss, 4)
            row["unplanned_rate_when_present"] = round(rate_pres, 4)
            row["missingness_risk_diff"] = round(rate_miss - rate_pres, 4)
        missing_summary.append(row)

    # 4. Numeric summary & anomalies
    numeric_summary = []
    anomalies: dict[str, Any] = {}
    for col in NUMERIC_COLS:
        tr_s = pd.to_numeric(train[col], errors="coerce")
        te_s = pd.to_numeric(test[col], errors="coerce")
        ks_stat, ks_p = stats.ks_2samp(tr_s.dropna(), te_s.dropna())
        psi_val = compute_psi(tr_s.to_numpy(), te_s.to_numpy())
        entry: dict[str, Any] = {
            "column": col,
            "train_mean": round(float(tr_s.mean()), 3),
            "train_std": round(float(tr_s.std()), 3),
            "train_min": round(float(tr_s.min()), 3),
            "train_p50": round(float(tr_s.median()), 3),
            "train_p99": round(float(tr_s.quantile(0.99)), 3),
            "train_max": round(float(tr_s.max()), 3),
            "test_mean": round(float(te_s.mean()), 3),
            "test_p50": round(float(te_s.median()), 3),
            "test_max": round(float(te_s.max()), 3),
            "ks_stat": round(float(ks_stat), 4),
            "psi": round(float(psi_val), 4),
        }
        if col in PLAUSIBLE_BOUNDS:
            lo, hi = PLAUSIBLE_BOUNDS[col]
            tr_low = int((tr_s < lo).sum())
            tr_high = int((tr_s > hi).sum())
            te_low = int((te_s < lo).sum())
            te_high = int((te_s > hi).sum())
            entry["plausible_bounds"] = [lo, hi]
            entry["train_out_of_bounds"] = tr_low + tr_high
            entry["test_out_of_bounds"] = te_low + te_high
            if tr_low + tr_high + te_low + te_high > 0:
                anomalies[col] = {
                    "bounds": [lo, hi],
                    "train_below": tr_low,
                    "train_above": tr_high,
                    "test_below": te_low,
                    "test_above": te_high,
                    "train_examples": tr_s[(tr_s < lo) | (tr_s > hi)].head(10).tolist(),
                    "test_examples": te_s[(te_s < lo) | (te_s > hi)].head(10).tolist(),
                }
        numeric_summary.append(entry)

    # Logical consistency checks
    admit_dt = pd.to_datetime(train["admit_date"])
    disch_dt = pd.to_datetime(train["discharge_date"])
    los_diff = (disch_dt - admit_dt).dt.days
    los_mismatch_train = int((los_diff != train["length_of_stay_days"]).sum())

    admit_dt_te = pd.to_datetime(test["admit_date"])
    disch_dt_te = pd.to_datetime(test["discharge_date"])
    los_mismatch_test = int(((disch_dt_te - admit_dt_te).dt.days != test["length_of_stay_days"]).sum())

    prior_inconsistent_train = int((train["prior_admissions_6m"] > train["prior_admissions_12m"]).sum())
    prior_inconsistent_test = int((test["prior_admissions_6m"] > test["prior_admissions_12m"]).sum())

    sec_dx_actual_tr = train["secondary_dx_codes"].fillna("").apply(
        lambda x: 0 if str(x).strip() == "" else len([p for p in str(x).split(";") if p.strip()])
    )
    sec_dx_mismatch_tr = int((sec_dx_actual_tr != train["n_secondary_dx"]).sum())
    sec_dx_actual_te = test["secondary_dx_codes"].fillna("").apply(
        lambda x: 0 if str(x).strip() == "" else len([p for p in str(x).split(";") if p.strip()])
    )
    sec_dx_mismatch_te = int((sec_dx_actual_te != test["n_secondary_dx"]).sum())

    # Age rounding check (multiples of 5 or 10)
    age_mult5_tr = float((train["age"] % 5 == 0).mean())
    age_mult5_te = float((test["age"] % 5 == 0).mean())

    # 5. Categorical distributions & target rates
    categorical_summary: dict[str, list[dict[str, Any]]] = {}
    for col in CATEGORICAL_COLS:
        tr_vc = train[col].fillna("<MISSING>").value_counts(normalize=True)
        te_vc = test[col].fillna("<MISSING>").value_counts(normalize=True)
        tr_rates = train.assign(_val=train[col].fillna("<MISSING>")).groupby("_val")["unplanned_30d"].agg(["count", "mean"])
        rows = []
        for cat in sorted(set(tr_vc.index).union(set(te_vc.index))):
            rows.append({
                "category": str(cat),
                "train_count": int(tr_rates.loc[cat, "count"]) if cat in tr_rates.index else 0,
                "train_pct": round(100.0 * float(tr_vc.get(cat, 0.0)), 2),
                "test_pct": round(100.0 * float(te_vc.get(cat, 0.0)), 2),
                "unplanned_rate": round(float(tr_rates.loc[cat, "mean"]), 4) if cat in tr_rates.index else None,
            })
        categorical_summary[col] = rows

    # 6. Weekly discharge volumes & readmission rates
    train_wk = train.merge(labels[["encounter_id", "discharge_week_start"]], on="encounter_id")
    weekly_train = (
        train_wk.groupby("discharge_week_start")
        .agg(n_discharges=("encounter_id", "count"), n_unplanned=("unplanned_30d", "sum"), unplanned_rate=("unplanned_30d", "mean"))
        .reset_index()
        .sort_values("discharge_week_start")
    )
    test_dt = pd.to_datetime(test["discharge_date"])
    test_wk_start = (test_dt - pd.to_timedelta(test_dt.dt.weekday, unit="D")).dt.strftime("%Y-%m-%d")
    weekly_test = (
        test.assign(discharge_week_start=test_wk_start)
        .groupby("discharge_week_start")
        .agg(n_discharges=("encounter_id", "count"))
        .reset_index()
        .sort_values("discharge_week_start")
    )

    # 7. Patient multiplicity
    tr_stays_per_pt = train.groupby("patient_id").size()
    te_stays_per_pt = test.groupby("patient_id").size()

    # Generate visualizations
    _generate_figures(train_wk, weekly_train, weekly_test, categorical_summary, missing_summary, paths.figures_dir)

    audit_report = {
        "dimensions": {
            "train_rows": int(len(train)),
            "train_cols": int(train.shape[1]),
            "test_rows": int(len(test)),
            "test_cols": int(test.shape[1]),
            "icd10_ref_rows": int(len(icd_ref)),
            "train_unique_encounters": int(train["encounter_id"].nunique()),
            "test_unique_encounters": int(test["encounter_id"].nunique()),
            "train_unique_patients": int(train["patient_id"].nunique()),
            "test_unique_patients": int(test["patient_id"].nunique()),
            "patient_overlap_train_test": len(patient_overlap),
            "encounter_overlap_train_test": len(encounter_overlap),
            "feature_schema_match": train_feature_cols == test_feature_cols,
            "label_alignment_ok": label_alignment_ok,
            "train_date_range": [str(train["discharge_date"].min()), str(train["discharge_date"].max())],
            "test_date_range": [str(test["discharge_date"].min()), str(test["discharge_date"].max())],
        },
        "labels": {
            "readmission_type_counts": {str(k): int(v) for k, v in readm_counts.items()},
            "any_readmitted_30d_rate": round(any_readm_rate, 6),
            "unplanned_30d_rate": round(unplanned_rate, 6),
            "planned_30d_rate": round(any_readm_rate - unplanned_rate, 6),
        },
        "patient_multiplicity": {
            "train_max_stays_per_patient": int(tr_stays_per_pt.max()),
            "train_patients_with_multiple_stays": int((tr_stays_per_pt > 1).sum()),
            "train_pct_patients_multiple_stays": round(100.0 * float((tr_stays_per_pt > 1).mean()), 2),
            "test_max_stays_per_patient": int(te_stays_per_pt.max()),
        },
        "logical_checks": {
            "los_mismatch_train": los_mismatch_train,
            "los_mismatch_test": los_mismatch_test,
            "prior_6m_gt_12m_train": prior_inconsistent_train,
            "prior_6m_gt_12m_test": prior_inconsistent_test,
            "n_secondary_dx_mismatch_train": sec_dx_mismatch_tr,
            "n_secondary_dx_mismatch_test": sec_dx_mismatch_te,
            "age_multiple_of_5_pct_train": round(100.0 * age_mult5_tr, 2),
            "age_multiple_of_5_pct_test": round(100.0 * age_mult5_te, 2),
        },
        "missingness": missing_summary,
        "numeric_summary": numeric_summary,
        "anomalies": anomalies,
        "categorical_summary": categorical_summary,
        "weekly_summary": {
            "train_n_weeks": int(len(weekly_train)),
            "train_weekly_discharges_min_max_mean": [
                int(weekly_train["n_discharges"].min()),
                int(weekly_train["n_discharges"].max()),
                round(float(weekly_train["n_discharges"].mean()), 1),
            ],
            "train_weekly_unplanned_rate_min_max": [
                round(float(weekly_train["unplanned_rate"].min()), 4),
                round(float(weekly_train["unplanned_rate"].max()), 4),
            ],
            "test_n_weeks": int(len(weekly_test)),
            "test_weekly_discharges_min_max_mean": [
                int(weekly_test["n_discharges"].min()),
                int(weekly_test["n_discharges"].max()),
                round(float(weekly_test["n_discharges"].mean()), 1),
            ],
        },
    }

    out_json = paths.reports_dir / "data_audit_summary.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(audit_report, f, indent=2)
    return audit_report


def _generate_figures(
    train_wk: pd.DataFrame,
    weekly_train: pd.DataFrame,
    weekly_test: pd.DataFrame,
    categorical_summary: dict[str, list[dict[str, Any]]],
    missing_summary: list[dict[str, Any]],
    figures_dir: Path,
) -> None:
    plt.style.use("seaborn-v0_8-whitegrid")

    # 1. Weekly discharge volume & unplanned readmission rate
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 7), sharex=False)
    ax1.plot(range(len(weekly_train)), weekly_train["n_discharges"], label="Train weekly discharges", color="#1f77b4", marker="o", markersize=3)
    test_x = range(len(weekly_train), len(weekly_train) + len(weekly_test))
    ax1.plot(test_x, weekly_test["n_discharges"], label="Test weekly discharges", color="#ff7f0e", marker="o", markersize=3)
    ax1.axhline(50, color="red", linestyle="--", linewidth=1.2, label="Care team capacity (50/week)")
    ax1.set_title("Weekly Discharge Volume (Train vs Test) & 50-Call Capacity")
    ax1.set_ylabel("Discharges / Week")
    ax1.legend()

    ax2.plot(range(len(weekly_train)), weekly_train["unplanned_rate"] * 100, color="#d62728", marker="o", markersize=3)
    ax2.axhline(train_wk["unplanned_30d"].mean() * 100, color="black", linestyle="--", linewidth=1, label="Train mean (13.5%)")
    ax2.set_title("Train Weekly 30-Day Unplanned Readmission Rate (%)")
    ax2.set_ylabel("Unplanned Rate (%)")
    ax2.set_xlabel("Week Index (Chronological)")
    ax2.legend()
    plt.tight_layout()
    fig.savefig(figures_dir / "weekly_volume_and_rate.png", dpi=150)
    plt.close(fig)

    # 2. Informative missingness
    miss_rows = [r for r in missing_summary if "unplanned_rate_when_missing" in r]
    if miss_rows:
        fig, ax = plt.subplots(figsize=(10, 5))
        cols = [r["column"] for r in miss_rows]
        x = np.arange(len(cols))
        w = 0.35
        ax.bar(x - w / 2, [r["unplanned_rate_when_present"] * 100 for r in miss_rows], w, label="Present", color="#2ca02c")
        ax.bar(x + w / 2, [r["unplanned_rate_when_missing"] * 100 for r in miss_rows], w, label="Missing", color="#d62728")
        ax.set_xticks(x)
        ax.set_xticklabels(cols, rotation=35, ha="right")
        ax.set_ylabel("Unplanned 30d Readmission Rate (%)")
        ax.set_title("Informative Missingness: Readmission Rate When Feature Is Present vs Missing")
        ax.legend()
        plt.tight_layout()
        fig.savefig(figures_dir / "informative_missingness.png", dpi=150)
        plt.close(fig)

    # 3. Unplanned readmission rate by Department & Disposition
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13, 5))
    dept = sorted(categorical_summary["department"], key=lambda r: r["unplanned_rate"] or 0, reverse=True)
    ax1.barh([r["category"] for r in dept], [(r["unplanned_rate"] or 0) * 100 for r in dept], color="#1f77b4")
    ax1.invert_yaxis()
    ax1.set_xlabel("Unplanned Readmission Rate (%)")
    ax1.set_title("Readmission Rate by Department")

    disp = sorted(categorical_summary["discharge_disposition"], key=lambda r: r["unplanned_rate"] or 0, reverse=True)
    ax2.barh([r["category"] for r in disp], [(r["unplanned_rate"] or 0) * 100 for r in disp], color="#9467bd")
    ax2.invert_yaxis()
    ax2.set_xlabel("Unplanned Readmission Rate (%)")
    ax2.set_title("Readmission Rate by Discharge Disposition")
    plt.tight_layout()
    fig.savefig(figures_dir / "readmission_by_dept_and_disposition.png", dpi=150)
    plt.close(fig)

    # 4. Train vs Test categorical shift (admission_type & department)
    fig, ax = plt.subplots(figsize=(10, 5))
    depts = [r["category"] for r in categorical_summary["department"]]
    x = np.arange(len(depts))
    w = 0.35
    ax.bar(x - w / 2, [r["train_pct"] for r in categorical_summary["department"]], w, label="Train %", color="#1f77b4")
    ax.bar(x + w / 2, [r["test_pct"] for r in categorical_summary["department"]], w, label="Test %", color="#ff7f0e")
    ax.set_xticks(x)
    ax.set_xticklabels(depts, rotation=30, ha="right")
    ax.set_ylabel("Share of Discharges (%)")
    ax.set_title("Train vs Test Distribution Shift by Department")
    ax.legend()
    plt.tight_layout()
    fig.savefig(figures_dir / "train_test_department_shift.png", dpi=150)
    plt.close(fig)


if __name__ == "__main__":
    res = run_data_audit()
    print(json.dumps(res["dimensions"], indent=2))
    print(json.dumps(res["labels"], indent=2))
    print(json.dumps(res["logical_checks"], indent=2))
