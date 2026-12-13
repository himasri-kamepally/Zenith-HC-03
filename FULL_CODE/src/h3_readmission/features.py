"""Deterministic, discharge-time feature engineering pipeline for H3."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from h3_readmission.preprocessing import LAB_COLS

CATEGORICAL_FEATURES = [
    "sex",
    "payer_type",
    "admission_type",
    "department",
    "discharge_disposition",
    "followup_scheduled_clean",
    "primary_dx_cat3",
    "primary_dx_chapter",
    "days_since_last_discharge_bucket",
]

BASELINE_NUM_FEATURES = [
    "age",
    "length_of_stay_days",
    "prior_admissions_6m",
    "prior_admissions_12m",
    "prior_ed_visits_12m",
    "n_discharge_medications",
    "n_secondary_dx",
    "hb_g_dl",
    "albumin_g_dl",
]

FEATURE_GROUPS: dict[str, list[str]] = {
    "baseline_num": BASELINE_NUM_FEATURES,
    "utilization": [
        "prior_admissions_6m",
        "prior_admissions_12m",
        "prior_ed_visits_12m",
        "prior_admissions_6m_to_12m_ratio",
        "prior_admissions_prev_6m_to_12m",
        "total_prior_visits_12m",
        "has_prior_admission",
        "days_since_last_discharge_capped_365",
        "days_since_last_discharge_log1p",
        "recent_readmission_30d_flag",
        "recent_readmission_90d_flag",
        "days_since_last_discharge_bucket",
    ],
    "dx_proc": [
        "primary_dx_cat3",
        "primary_dx_chapter",
        "n_secondary_dx",
        "is_planned_chemo_or_dialysis_dx",
        "comorb_heart_failure",
        "comorb_ckd",
        "comorb_copd_asthma",
        "comorb_diabetes",
        "comorb_liver_cirrhosis",
        "comorb_sepsis",
        "comorb_stroke",
        "comorb_malignancy",
        "comorb_anaemia",
        "comorb_electrolyte_disorder",
        "comorbidity_count_major",
        "n_procedures",
        "has_procedures",
        "proc_dialysis",
        "proc_transfusion",
        "proc_icu_or_ventilation",
        "proc_surgery",
        "proc_oxygen",
    ],
    "adm_disch": [
        "admission_type",
        "department",
        "discharge_disposition",
        "followup_scheduled_clean",
        "is_emergency",
        "is_lama_dama",
        "is_no_followup",
        "length_of_stay_days",
        "los_log1p",
        "long_stay_flag",
        "n_discharge_medications",
        "polypharmacy_8plus",
        "high_polypharmacy_10plus",
    ],
    "labs": [
        "hb_g_dl",
        "creatinine_mg_dl",
        "sodium_mmol_l",
        "potassium_mmol_l",
        "albumin_g_dl",
        "hba1c_pct",
        "wbc_10e9_l",
        "creatinine_log1p",
        "wbc_log1p",
        "hb_g_dl_is_missing",
        "creatinine_mg_dl_is_missing",
        "sodium_mmol_l_is_missing",
        "potassium_mmol_l_is_missing",
        "albumin_g_dl_is_missing",
        "hba1c_pct_is_missing",
        "wbc_10e9_l_is_missing",
        "days_since_last_discharge_is_missing",
        "followup_scheduled_is_missing",
        "procedures_is_missing",
        "secondary_dx_codes_is_missing",
        "hb_unit_error_flag",
        "creatinine_unit_error_flag",
        "creatinine_ambiguous_flag",
        "sodium_unit_error_flag",
        "potassium_unit_error_flag",
        "hba1c_unit_error_flag",
        "wbc_unit_error_flag",
        "n_labs_ordered",
        "n_abnormal_labs",
        "anaemia_hb_lt_10",
        "severe_anaemia_hb_lt_8",
        "renal_cr_gt_1_5",
        "severe_renal_cr_gt_3_0",
        "hyponatraemia_na_lt_135",
        "hyperkalaemia_k_gt_5_0",
        "hypokalaemia_k_lt_3_5",
        "hypoalbuminaemia_alb_lt_3_0",
        "leukocytosis_wbc_gt_11",
        "poor_glycaemic_hba1c_ge_8",
    ],
    "demographics": [
        "age",
        "sex",
        "payer_type",
    ],
    "interactions": [
        "polypharmacy_x_no_followup",
        "meds_x_prior_admit",
        "lama_x_prior_admit",
        "chronic_x_recurrent",
        "hf_or_ckd_x_electrolyte",
        "elderly_x_polypharmacy",
    ],
}


def get_feature_columns(
    groups: list[str] | None = None,
    include_sex: bool = True,
    include_payer: bool = True,
    include_age: bool = True,
) -> list[str]:
    selected = groups or ["utilization", "dx_proc", "adm_disch", "labs", "demographics", "interactions"]
    cols: list[str] = []
    seen: set[str] = set()
    for g in selected:
        for c in FEATURE_GROUPS[g]:
            if c not in seen:
                cols.append(c)
                seen.add(c)
    if not include_sex and "sex" in cols:
        cols.remove("sex")
    if not include_payer and "payer_type" in cols:
        cols.remove("payer_type")
    if not include_age:
        cols = [c for c in cols if c not in ("age", "elderly_x_polypharmacy")]
    return cols


def _bucket_days_since_last(val: float) -> str:
    if pd.isna(val):
        return "NONE"
    if val <= 30:
        return "<=30d"
    if val <= 90:
        return "31-90d"
    if val <= 180:
        return "91-180d"
    if val <= 365:
        return "181-365d"
    return ">365d"


def engineer_features(clean_df: pd.DataFrame) -> pd.DataFrame:
    """Create all deterministic, discharge-time features from a preprocessed dataframe."""
    out = clean_df.copy()

    # 1. Utilization
    p6 = out["prior_admissions_6m"].astype(float)
    p12 = out["prior_admissions_12m"].astype(float)
    ped = out["prior_ed_visits_12m"].astype(float)
    out["prior_admissions_6m_to_12m_ratio"] = np.where(p12 > 0, p6 / np.maximum(p12, 1.0), 0.0)
    out["prior_admissions_prev_6m_to_12m"] = np.maximum(p12 - p6, 0.0)
    out["total_prior_visits_12m"] = p12 + ped

    dsl = pd.to_numeric(out["days_since_last_discharge"], errors="coerce")
    out["has_prior_admission"] = dsl.notna().astype(np.int8)
    dsl_cap = dsl.clip(lower=0.0, upper=365.0)
    out["days_since_last_discharge_capped_365"] = dsl_cap
    out["days_since_last_discharge_log1p"] = np.log1p(dsl_cap)
    out["recent_readmission_30d_flag"] = ((dsl <= 30.0) & dsl.notna()).astype(np.int8)
    out["recent_readmission_90d_flag"] = ((dsl <= 90.0) & dsl.notna()).astype(np.int8)
    out["days_since_last_discharge_bucket"] = dsl.apply(_bucket_days_since_last).astype(str)

    # 2. Diagnosis & Comorbidities
    prim_c3 = out["primary_dx_cat3"].astype(str)
    sec_c3 = out["secondary_dx_cat3_set"].fillna("").astype(str)
    all_c3 = prim_c3 + ";" + sec_c3

    out["is_planned_chemo_or_dialysis_dx"] = prim_c3.isin(["Z51", "Z49", "Z99"]).astype(np.int8)
    out["comorb_heart_failure"] = all_c3.str.contains(r"\b(?:I50|I11)\b", regex=True).astype(np.int8)
    out["comorb_ckd"] = all_c3.str.contains(r"\bN18\b", regex=True).astype(np.int8)
    out["comorb_copd_asthma"] = all_c3.str.contains(r"\b(?:J44|J45|J46)\b", regex=True).astype(np.int8)
    out["comorb_diabetes"] = all_c3.str.contains(r"\b(?:E11|O24)\b", regex=True).astype(np.int8)
    out["comorb_liver_cirrhosis"] = all_c3.str.contains(r"\b(?:K70|K72|K74)\b", regex=True).astype(np.int8)
    out["comorb_sepsis"] = all_c3.str.contains(r"\bA41\b", regex=True).astype(np.int8)
    out["comorb_stroke"] = all_c3.str.contains(r"\b(?:I61|I63|I64|I69)\b", regex=True).astype(np.int8)
    out["comorb_malignancy"] = all_c3.str.contains(r"\bC\d{2}\b", regex=True).astype(np.int8)
    out["comorb_anaemia"] = all_c3.str.contains(r"\b(?:D50|D64|O99)\b", regex=True).astype(np.int8)
    out["comorb_electrolyte_disorder"] = all_c3.str.contains(r"\bE87\b", regex=True).astype(np.int8)
    out["comorbidity_count_major"] = (
        out["comorb_heart_failure"]
        + out["comorb_ckd"]
        + out["comorb_copd_asthma"]
        + out["comorb_diabetes"]
        + out["comorb_liver_cirrhosis"]
        + out["comorb_malignancy"]
        + out["comorb_stroke"]
    ).astype(np.int8)

    # Procedures
    proc_str = out["procedures"].fillna("").astype(str)
    out["n_procedures"] = proc_str.apply(
        lambda x: 0 if not x.strip() else len([p for p in x.split(";") if p.strip()])
    ).astype(np.int16)
    out["has_procedures"] = (out["n_procedures"] > 0).astype(np.int8)
    proc_low = proc_str.str.lower()
    out["proc_dialysis"] = proc_low.str.contains("dialysis|haemodialysis", regex=True).astype(np.int8)
    out["proc_transfusion"] = proc_low.str.contains("transfusion|prbc", regex=True).astype(np.int8)
    out["proc_icu_or_ventilation"] = proc_low.str.contains("icu|ventilat|intubat|central line", regex=True).astype(np.int8)
    out["proc_surgery"] = proc_low.str.contains("surgery|lapar|caesarean|fixation|debridement|appendic|cholecyst", regex=True).astype(np.int8)
    out["proc_oxygen"] = proc_low.str.contains("oxygen|nebuli", regex=True).astype(np.int8)

    # 3. Admission & Discharge
    out["is_emergency"] = (out["admission_type"] == "Emergency").astype(np.int8)
    out["is_lama_dama"] = out["discharge_disposition"].astype(str).str.startswith("LAMA").astype(np.int8)
    out["is_no_followup"] = (out["followup_scheduled_clean"] == "N").astype(np.int8)
    out["los_log1p"] = np.log1p(np.maximum(out["length_of_stay_days"].astype(float), 0.0))
    out["long_stay_flag"] = (out["length_of_stay_days"] >= 7).astype(np.int8)
    meds = out["n_discharge_medications"].astype(float)
    out["polypharmacy_8plus"] = (meds >= 8).astype(np.int8)
    out["high_polypharmacy_10plus"] = (meds >= 10).astype(np.int8)

    # 4. Labs & clinical thresholds
    hb = out["hb_g_dl"].astype(float)
    cr = out["creatinine_mg_dl"].astype(float)
    na = out["sodium_mmol_l"].astype(float)
    k = out["potassium_mmol_l"].astype(float)
    alb = out["albumin_g_dl"].astype(float)
    hba = out["hba1c_pct"].astype(float)
    wbc = out["wbc_10e9_l"].astype(float)

    out["creatinine_log1p"] = np.log1p(np.maximum(cr, 0.0))
    out["wbc_log1p"] = np.log1p(np.maximum(wbc, 0.0))
    out["n_labs_ordered"] = sum(out[c].notna().astype(np.int8) for c in LAB_COLS)

    out["anaemia_hb_lt_10"] = (hb < 10.0).astype(np.int8)
    out["severe_anaemia_hb_lt_8"] = (hb < 8.0).astype(np.int8)
    out["renal_cr_gt_1_5"] = (cr > 1.5).astype(np.int8)
    out["severe_renal_cr_gt_3_0"] = (cr > 3.0).astype(np.int8)
    out["hyponatraemia_na_lt_135"] = (na < 135.0).astype(np.int8)
    out["hyperkalaemia_k_gt_5_0"] = (k > 5.0).astype(np.int8)
    out["hypokalaemia_k_lt_3_5"] = (k < 3.5).astype(np.int8)
    out["hypoalbuminaemia_alb_lt_3_0"] = (alb < 3.0).astype(np.int8)
    out["leukocytosis_wbc_gt_11"] = (wbc > 11.0).astype(np.int8)
    out["poor_glycaemic_hba1c_ge_8"] = (hba >= 8.0).astype(np.int8)

    out["n_abnormal_labs"] = (
        out["anaemia_hb_lt_10"]
        + out["renal_cr_gt_1_5"]
        + out["hyponatraemia_na_lt_135"]
        + (out["hyperkalaemia_k_gt_5_0"] | out["hypokalaemia_k_lt_3_5"]).astype(np.int8)
        + out["hypoalbuminaemia_alb_lt_3_0"]
        + out["leukocytosis_wbc_gt_11"]
    ).astype(np.int8)

    # 5. Interactions
    out["polypharmacy_x_no_followup"] = (out["polypharmacy_8plus"] & out["is_no_followup"]).astype(np.int8)
    out["meds_x_prior_admit"] = meds * (p6 + 1.0)
    out["lama_x_prior_admit"] = (out["is_lama_dama"] & (p12 >= 1)).astype(np.int8)
    out["chronic_x_recurrent"] = ((out["comorbidity_count_major"] >= 1) & (p6 >= 1)).astype(np.int8)
    out["hf_or_ckd_x_electrolyte"] = (
        (out["comorb_heart_failure"] | out["comorb_ckd"])
        & (out["hyponatraemia_na_lt_135"] | out["hyperkalaemia_k_gt_5_0"] | out["hypokalaemia_k_lt_3_5"])
    ).astype(np.int8)
    out["elderly_x_polypharmacy"] = (out["age"] >= 65).astype(float) * meds

    return out
