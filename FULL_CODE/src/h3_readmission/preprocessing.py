"""Feature cleaning, lab unit normalization, and missingness handling for H3."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from h3_readmission.icd10 import ICD10Normalizer

LAB_COLS = [
    "hb_g_dl",
    "creatinine_mg_dl",
    "sodium_mmol_l",
    "potassium_mmol_l",
    "albumin_g_dl",
    "hba1c_pct",
    "wbc_10e9_l",
]


@dataclass(frozen=True)
class LabCleaningStats:
    hb_gl_converted: int
    creatinine_umol_converted: int
    sodium_decimal_fixed: int
    potassium_decimal_fixed: int
    hba1c_ifcc_converted: int
    wbc_ul_converted: int


def clean_labs(df: pd.DataFrame) -> tuple[pd.DataFrame, LabCleaningStats]:
    """Normalize known lab unit errors and slipped decimal points without using target labels.

    Returns a copy with cleaned lab columns, unit_error_flag columns, and missingness flags.
    """
    out = df.copy()

    # Track missingness and preserve raw lab measurements BEFORE any cleaning
    for col in LAB_COLS:
        if col in out.columns:
            out[f"{col}_raw"] = pd.to_numeric(out[col], errors="coerce")
            out[f"{col}_is_missing"] = out[col].isna().astype(np.int8)
    for col in ["days_since_last_discharge", "followup_scheduled", "procedures", "secondary_dx_codes"]:
        if col in out.columns:
            out[f"{col}_is_missing"] = out[col].isna().astype(np.int8)

    # 1. Haemoglobin: values > 30 are g/L instead of g/dL (divide by 10)
    hb = pd.to_numeric(out["hb_g_dl"], errors="coerce")
    hb_mask = hb > 30.0
    out["hb_unit_error_flag"] = hb_mask.astype(np.int8)
    out["hb_g_dl"] = np.where(hb_mask, hb / 10.0, hb)

    # 2. Creatinine: values > 35 are umol/L (divide by 88.4); (20, 35] is ambiguous -> flag and set NaN conservatively
    cr = pd.to_numeric(out["creatinine_mg_dl"], errors="coerce")
    cr_ambig = (cr > 20.0) & (cr <= 35.0)
    cr_mask = cr > 35.0
    out["creatinine_unit_error_flag"] = cr_mask.astype(np.int8)
    out["creatinine_ambiguous_flag"] = cr_ambig.astype(np.int8)
    cr_clean = np.where(cr_mask, cr / 88.4, cr)
    out["creatinine_mg_dl"] = np.where(cr_ambig, np.nan, cr_clean)

    # 3. Sodium: values < 25 are slipped decimal (multiply by 10)
    na = pd.to_numeric(out["sodium_mmol_l"], errors="coerce")
    na_mask = na < 25.0
    out["sodium_unit_error_flag"] = na_mask.astype(np.int8)
    out["sodium_mmol_l"] = np.where(na_mask, na * 10.0, na)

    # 4. Potassium: values > 15 are slipped decimal (divide by 10)
    k = pd.to_numeric(out["potassium_mmol_l"], errors="coerce")
    k_mask = k > 15.0
    out["potassium_unit_error_flag"] = k_mask.astype(np.int8)
    out["potassium_mmol_l"] = np.where(k_mask, k / 10.0, k)

    # 5. HbA1c: values > 25 are IFCC mmol/mol -> NGSP % = (mmol/mol / 10.929) + 2.15
    hba = pd.to_numeric(out["hba1c_pct"], errors="coerce")
    hba_mask = hba > 25.0
    out["hba1c_unit_error_flag"] = hba_mask.astype(np.int8)
    out["hba1c_pct"] = np.where(hba_mask, (hba / 10.929) + 2.15, hba)

    # 6. WBC: values > 200 are cells/uL instead of 10^9/L (divide by 1000)
    wbc = pd.to_numeric(out["wbc_10e9_l"], errors="coerce")
    wbc_mask = wbc > 200.0
    out["wbc_unit_error_flag"] = wbc_mask.astype(np.int8)
    out["wbc_10e9_l"] = np.where(wbc_mask, wbc / 1000.0, wbc)

    stats = LabCleaningStats(
        hb_gl_converted=int(hb_mask.sum()),
        creatinine_umol_converted=int(cr_mask.sum()),
        sodium_decimal_fixed=int(na_mask.sum()),
        potassium_decimal_fixed=int(k_mask.sum()),
        hba1c_ifcc_converted=int(hba_mask.sum()),
        wbc_ul_converted=int(wbc_mask.sum()),
    )
    return out, stats


def preprocess_dataframe(
    df: pd.DataFrame,
    normalizer: ICD10Normalizer | None = None,
) -> tuple[pd.DataFrame, LabCleaningStats]:
    """Deterministic row-wise preprocessing (no target or cross-row fitting)."""
    norm = normalizer or ICD10Normalizer()
    out, lab_stats = clean_labs(df)

    # Normalize primary diagnosis
    prim_res = [
        norm.normalize_code(c, d)
        for c, d in zip(out["primary_dx_code"], out.get("primary_dx_desc", pd.Series([""] * len(out))))
    ]
    out["primary_dx_norm"] = [r.normalized_code for r in prim_res]
    out["primary_dx_cat3"] = [r.category_3char for r in prim_res]
    out["primary_dx_chapter"] = [r.chapter for r in prim_res]
    out["primary_dx_quality_flag"] = [r.quality_flag for r in prim_res]

    # Normalize secondary diagnoses
    sec_norm_lists = [norm.normalize_secondary_list(s) for s in out["secondary_dx_codes"]]
    out["secondary_dx_norm"] = [";".join(x.normalized_code for x in lst) for lst in sec_norm_lists]
    out["secondary_dx_cat3_set"] = [";".join(sorted({x.category_3char for x in lst})) for lst in sec_norm_lists]

    # Standardize followup_scheduled missingness as explicit category
    out["followup_scheduled_clean"] = out["followup_scheduled"].astype("string").fillna("UNKNOWN").astype(str).str.strip()

    # Discharge and admit date calendar validation/features (available at discharge)
    try:
        admit_dt = pd.to_datetime(out["admit_date"])
        if admit_dt.isna().any():
            raise ValueError("admit_date contains missing or unparseable values.")
    except Exception as exc:
        raise ValueError(f"Invalid admit_date value(s): {exc}") from exc

    try:
        disch_dt = pd.to_datetime(out["discharge_date"])
        if disch_dt.isna().any():
            raise ValueError("discharge_date contains missing or unparseable values.")
    except Exception as exc:
        raise ValueError(f"Invalid discharge_date value(s): {exc}") from exc

    out["discharge_dayofweek"] = disch_dt.dt.day_of_week.astype(np.int8)
    out["discharge_week_start"] = (disch_dt - pd.to_timedelta(disch_dt.dt.day_of_week, unit="D")).dt.strftime("%Y-%m-%d")
    return out, lab_stats
