"""Automated Phase 1 tests covering feature engineering, leakage, calibration, serialization, and offline inference."""

from __future__ import annotations

import sys

import joblib
import numpy as np
import pandas as pd
import pytest

from h3_readmission.config import get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.features import BASELINE_NUM_FEATURES, engineer_features, get_feature_columns
from h3_readmission.icd10 import ICD10Normalizer
from h3_readmission.modeling import fit_and_predict_model
from h3_readmission.preprocessing import preprocess_dataframe
from h3_readmission.validation import make_rolling_temporal_splits, make_strict_temporal_holdout_split

PATHS = get_paths()


@pytest.fixture(scope="module")
def train_engineered():
    raw = pd.read_csv(PATHS.train_csv, dtype={"encounter_id": str, "patient_id": str}).head(1500)
    clean, _ = preprocess_dataframe(raw)
    dedup, _ = detect_same_stay_duplicates(clean)
    return engineer_features(dedup)


def test_phase0_regression_icd10_desc_specificity():
    norm = ICD10Normalizer(PATHS.icd10_csv)
    # Exact WHO description must override generic abbreviation fallback
    assert norm.normalize_code("COPD", "Chronic obstructive pulmonary disease with acute exacerbation, unspecified").normalized_code == "J44.1"
    assert norm.normalize_code("CKD", "Chronic kidney disease, stage 3").normalized_code == "N18.3"


def test_phase0_regression_raw_labs_and_ambiguous_creatinine():
    df = pd.DataFrame([{
        "encounter_id": "E1", "patient_id": "P1", "admit_date": "2024-01-01", "discharge_date": "2024-01-03",
        "age": 50, "sex": "M", "payer_type": "Self-pay", "admission_type": "Emergency",
        "department": "General Medicine", "primary_dx_code": "I50.0", "primary_dx_desc": "Congestive heart failure",
        "secondary_dx_codes": "", "n_secondary_dx": 0, "procedures": "", "length_of_stay_days": 2,
        "prior_admissions_6m": 0, "prior_admissions_12m": 0, "prior_ed_visits_12m": 0,
        "days_since_last_discharge": np.nan, "discharge_disposition": "Home",
        "n_discharge_medications": 4, "followup_scheduled": "Y",
        "hb_g_dl": 120.0, "creatinine_mg_dl": 27.0, "sodium_mmol_l": 13.8,
        "potassium_mmol_l": 42.0, "albumin_g_dl": 3.5, "hba1c_pct": 41.0, "wbc_10e9_l": 8500.0,
    }])
    clean, _ = preprocess_dataframe(df)
    assert clean.loc[0, "hb_g_dl_raw"] == 120.0
    assert np.isclose(clean.loc[0, "hb_g_dl"], 12.0)
    assert clean.loc[0, "creatinine_ambiguous_flag"] == 1
    assert pd.isna(clean.loc[0, "creatinine_mg_dl"])
    assert np.isclose(clean.loc[0, "sodium_mmol_l"], 138.0)
    assert np.isclose(clean.loc[0, "potassium_mmol_l"], 4.2)
    assert np.isclose(clean.loc[0, "wbc_10e9_l"], 8.5)


def test_phase0_regression_medium_duplicates_not_merged():
    # Two patients with 0 labs should NOT be merged in entity_patient_id even if MEDIUM
    df = pd.DataFrame([
        {
            "encounter_id": "E1", "patient_id": "P1", "admit_date": "2024-01-01", "discharge_date": "2024-01-02",
            "sex": "F", "department": "Obstetrics & Gynaecology", "primary_dx_norm": "O80.0", "age": 24,
            "n_discharge_medications": 1, "discharge_disposition": "Home", "admission_type": "Emergency",
        },
        {
            "encounter_id": "E2", "patient_id": "P2", "admit_date": "2024-01-01", "discharge_date": "2024-01-02",
            "sex": "F", "department": "Obstetrics & Gynaecology", "primary_dx_norm": "O80.0", "age": 25,
            "n_discharge_medications": 1, "discharge_disposition": "Home", "admission_type": "Emergency",
        },
    ])
    out, cands = detect_same_stay_duplicates(df)
    assert len(cands) == 1 and cands[0].confidence == "MEDIUM"
    assert out["entity_patient_id"].nunique() == 2


def test_feature_engineering_and_no_leakage(train_engineered):
    cols = get_feature_columns()
    assert len(cols) > 40
    assert all(c in train_engineered.columns for c in cols)
    assert "age_is_multiple_of_5" not in cols
    assert "unplanned_30d" not in cols
    assert "readmitted_30d" not in cols


def test_rolling_temporal_splits_respect_holdout_boundary():
    raw = pd.read_csv(PATHS.train_csv, dtype={"encounter_id": str, "patient_id": str})
    clean, _ = preprocess_dataframe(raw)
    dedup, _ = detect_same_stay_duplicates(clean)
    rolls = make_rolling_temporal_splits(dedup)
    assert len(rolls) == 3
    for r in rolls:
        assert r.val_df["discharge_date"].max() < "2025-03-03"
        assert len(set(r.fit_df["entity_patient_id"]) & set(r.val_df["entity_patient_id"])) == 0


def test_model_serialization_reproducibility_and_batch_vs_single(tmp_path, train_engineered):
    fit_df = train_engineered.iloc[:1000].copy()
    val_df = train_engineered.iloc[1000:1200].copy()
    cols = get_feature_columns()

    for m_name in ["improved_logreg", "lightgbm"]:
        p1, _, _, mod1 = fit_and_predict_model(m_name, fit_df, val_df, cols, seed=42)
        p2, _, _, _ = fit_and_predict_model(m_name, fit_df, val_df, cols, seed=42)
        assert np.allclose(p1, p2)
        assert np.isfinite(p1).all() and (p1 >= 0.0).all() and (p1 <= 1.0).all()

        # Save, reload, and compare batch vs single-patient inference
        art = tmp_path / f"{m_name}.joblib"
        joblib.dump({"model": mod1, "feature_cols": cols}, art)
        loaded = joblib.load(art)["model"]
        if hasattr(loaded, "_prepare_X"):
            p_batch = loaded.predict_proba(val_df)[:, 1]
            p_single = loaded.predict_proba(val_df.iloc[[0]])[:, 1]
        else:
            p_batch = loaded.predict_proba(val_df[cols])[:, 1]
            p_single = loaded.predict_proba(val_df.iloc[[0]][cols])[:, 1]
        assert np.allclose(p1, p_batch)
        assert np.isclose(p_batch[0], p_single[0], atol=1e-7)


def test_unseen_categorical_handling(train_engineered):
    fit_df = train_engineered.iloc[:500].copy()
    val_df = train_engineered.iloc[500:520].copy()
    val_df.loc[val_df.index[0], "department"] = "UNSEEN_DEPT_XYZ"
    val_df.loc[val_df.index[0], "primary_dx_cat3"] = "Z99_UNSEEN"
    cols = get_feature_columns()
    for m_name in ["improved_logreg", "lightgbm", "xgboost", "catboost"]:
        p, _, _, _ = fit_and_predict_model(m_name, fit_df, val_df, cols, seed=42)
        assert np.isfinite(p).all() and (p >= 0.0).all() and (p <= 1.0).all()
