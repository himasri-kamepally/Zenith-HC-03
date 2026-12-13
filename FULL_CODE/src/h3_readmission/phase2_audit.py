"""Phase 2 Validation Exposure Audit and Population/Prevalence Shift Investigation."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.data_audit import compute_psi
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.preprocessing import preprocess_dataframe
from h3_readmission.validation import (
    make_organizer_temporal_split,
    make_rolling_temporal_splits,
    make_strict_temporal_holdout_split,
)


def run_exposure_and_shift_audit(paths: ProjectPaths | None = None, seed: int = 42) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)

    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    raw_test = pd.read_csv(paths.test_csv, dtype={"encounter_id": str, "patient_id": str})
    clean_train, _ = preprocess_dataframe(raw_train)
    dedup_train, _ = detect_same_stay_duplicates(clean_train)

    strict_split = make_strict_temporal_holdout_split(dedup_train, seed=seed)
    org_split = make_organizer_temporal_split(dedup_train)
    rolling = make_rolling_temporal_splits(dedup_train, seed=seed)

    holdout = strict_split.holdout_df
    assert holdout is not None
    hold_eids = set(holdout["encounter_id"])
    hold_ents = set(holdout["entity_patient_id"])

    def _overlap(df: pd.DataFrame, name: str) -> dict[str, Any]:
        eids = set(df["encounter_id"])
        ents = set(df["entity_patient_id"])
        return {
            "cohort": name,
            "n_encounters": int(len(df)),
            "n_entities": int(len(ents)),
            "holdout_encounter_overlap": len(hold_eids & eids),
            "holdout_entity_overlap": len(hold_ents & ents),
            "date_min": str(df["discharge_date"].min()),
            "date_max": str(df["discharge_date"].max()),
        }

    exposure_audit = {
        "protected_holdout": _overlap(holdout, "protected_holdout"),
        "cohorts_checked": [
            _overlap(strict_split.fit_df, "strict_fit"),
            _overlap(strict_split.val_df, "strict_dev_val"),
            *[_overlap(r.fit_df, f"{r.name}_fit") for r in rolling],
            *[_overlap(r.val_df, f"{r.name}_val") for r in rolling],
            _overlap(org_split.val_df, "phase1_org_val"),
            _overlap(dedup_train, "phase1_full_oof"),
        ],
        "buffer_verification": {
            "strict_fit_max_discharge": str(strict_split.fit_df["discharge_date"].max()),
            "strict_dev_val_min_discharge": str(strict_split.val_df["discharge_date"].min()),
            "strict_buffer_days": int(
                (pd.to_datetime(strict_split.val_df["discharge_date"].min())
                 - pd.to_datetime(strict_split.fit_df["discharge_date"].max())).days
            ),
            "strict_dev_val_max_discharge": str(strict_split.val_df["discharge_date"].max()),
            "holdout_min_discharge": str(holdout["discharge_date"].min()),
        },
    }

    # 2. Population & Prevalence Shift Analysis
    # Compare: full_train vs strict_fit vs index-sampled strict_fit (random/earliest/latest) vs strict_dev_val vs org_val vs holdout
    fit_df = strict_split.fit_df
    fit_idx_random = fit_df.sample(frac=1, random_state=seed).drop_duplicates("entity_patient_id")
    fit_idx_earliest = fit_df.sort_values("discharge_date").drop_duplicates("entity_patient_id", keep="first")
    fit_idx_latest = fit_df.sort_values("discharge_date").drop_duplicates("entity_patient_id", keep="last")

    # Also compare patients with 1 stay vs >1 stay in fit_df
    stay_counts = fit_df.groupby("entity_patient_id").size()
    single_stay_ents = set(stay_counts[stay_counts == 1].index)
    multi_stay_ents = set(stay_counts[stay_counts > 1].index)

    def _cohort_profile(df: pd.DataFrame, name: str, has_label: bool = True) -> dict[str, Any]:
        prof: dict[str, Any] = {
            "cohort": name,
            "n_encounters": int(len(df)),
            "n_entities": int(df["entity_patient_id"].nunique()) if "entity_patient_id" in df.columns else int(df["patient_id"].nunique()),
            "mean_age": round(float(df["age"].mean()), 2),
            "pct_female": round(100.0 * float((df["sex"] == "F").mean()), 2),
            "pct_emergency": round(100.0 * float((df["admission_type"] == "Emergency").mean()), 2),
            "pct_obgyn": round(100.0 * float((df["department"] == "Obstetrics & Gynaecology").mean()), 2),
            "pct_lama": round(100.0 * float(df["discharge_disposition"].str.startswith("LAMA").mean()), 2),
            "mean_prior_admit_6m": round(float(df["prior_admissions_6m"].mean()), 3),
            "mean_meds": round(float(df["n_discharge_medications"].mean()), 2),
            "pct_has_prior_admit": round(100.0 * float(df["days_since_last_discharge"].notna().mean()), 2),
        }
        if has_label:
            prof["unplanned_30d_rate"] = round(float(df["unplanned_30d"].mean()), 4)
            prof["planned_30d_rate"] = round(float((df["readmission_type"] == "planned").mean()), 4)
        return prof

    clean_test, _ = preprocess_dataframe(raw_test)
    dedup_test, _ = detect_same_stay_duplicates(clean_test)

    profiles = [
        _cohort_profile(dedup_train, "full_train"),
        _cohort_profile(fit_df, "strict_fit_multistay"),
        _cohort_profile(fit_df[fit_df["entity_patient_id"].isin(single_stay_ents)], "strict_fit_single_stay_patients"),
        _cohort_profile(fit_df[fit_df["entity_patient_id"].isin(multi_stay_ents)], "strict_fit_multi_stay_patients"),
        _cohort_profile(fit_idx_random, "strict_fit_index_random"),
        _cohort_profile(fit_idx_earliest, "strict_fit_index_earliest"),
        _cohort_profile(fit_idx_latest, "strict_fit_index_latest"),
        _cohort_profile(strict_split.val_df, "strict_dev_val"),
        _cohort_profile(org_split.val_df, "organizer_val"),
        _cohort_profile(holdout, "protected_holdout"),
        _cohort_profile(dedup_test, "official_test", has_label=False),
    ]

    # Covariate PSI: strict_fit vs strict_dev_val, and strict_fit vs official_test
    psi_checks = []
    for col in ["age", "length_of_stay_days", "prior_admissions_6m", "prior_admissions_12m", "n_discharge_medications", "days_since_last_discharge", "hb_g_dl", "albumin_g_dl"]:
        psi_dev = compute_psi(fit_df[col].to_numpy(dtype=float), strict_split.val_df[col].to_numpy(dtype=float))
        psi_test = compute_psi(fit_df[col].to_numpy(dtype=float), dedup_test[col].to_numpy(dtype=float))
        psi_checks.append({"feature": col, "psi_fit_vs_dev": round(psi_dev, 4), "psi_fit_vs_test": round(psi_test, 4)})

    out = {
        "exposure_audit": exposure_audit,
        "cohort_profiles": profiles,
        "covariate_psi": psi_checks,
    }
    with open(paths.reports_dir / "phase2_exposure_and_shift_audit.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2)
    return out


if __name__ == "__main__":
    res = run_exposure_and_shift_audit()
    print("=== EXPOSURE AUDIT ===")
    print(pd.DataFrame(res["exposure_audit"]["cohorts_checked"]).to_string(index=False))
    print("\n=== COHORT PROFILES ===")
    print(pd.DataFrame(res["cohort_profiles"]).to_string(index=False))
    print("\n=== COVARIATE PSI ===")
    print(pd.DataFrame(res["covariate_psi"]).to_string(index=False))
