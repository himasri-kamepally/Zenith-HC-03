"""Automated engineering & data-integrity tests for ZENITH'26 HC-03 Phase 0."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from h3_readmission.config import get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.experiment_framework import ExperimentConfigError, ExperimentSpec, assert_no_leakage_features
from h3_readmission.icd10 import ICD10Normalizer
from h3_readmission.preprocessing import preprocess_dataframe
from h3_readmission.validation import (
    make_grouped_oof_folds,
    make_organizer_temporal_split,
    make_strict_temporal_holdout_split,
)

PATHS = get_paths()


@pytest.fixture(scope="module")
def raw_data():
    train = pd.read_csv(PATHS.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(PATHS.train_labels_csv, dtype={"encounter_id": str})
    test = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str, "patient_id": str})
    return train, labels, test


def test_schema_and_encounter_uniqueness(raw_data):
    train, labels, test = raw_data
    label_cols = {"readmitted_30d", "readmission_type", "unplanned_30d"}
    assert set(train.columns) - label_cols == set(test.columns)
    assert train["encounter_id"].is_unique
    assert test["encounter_id"].is_unique
    assert labels["encounter_id"].is_unique
    assert len(set(train["encounter_id"]).intersection(set(test["encounter_id"]))) == 0


def test_label_alignment(raw_data):
    train, labels, _ = raw_data
    merged = train[["encounter_id", "readmitted_30d", "readmission_type", "unplanned_30d"]].merge(
        labels, on="encounter_id", suffixes=("_t", "_l")
    )
    assert len(merged) == len(train)
    assert (merged["unplanned_30d_t"] == merged["unplanned_30d_l"]).all()
    assert (merged["readmitted_30d_t"] == merged["readmitted_30d_l"]).all()
    assert (merged["readmission_type_t"] == merged["readmission_type_l"]).all()
    # Planned readmissions must count as 0 for unplanned_30d
    planned = merged[merged["readmission_type_t"] == "planned"]
    assert len(planned) > 0
    assert (planned["unplanned_30d_t"] == 0).all()


def test_icd10_normalization_100_pct_coverage(raw_data):
    train, _, test = raw_data
    norm = ICD10Normalizer(PATHS.icd10_csv)
    for df in (train, test):
        for c, d in zip(df["primary_dx_code"], df["primary_dx_desc"]):
            res = norm.normalize_code(c, d)
            assert not res.quality_flag.startswith("unmapped"), f"Unmapped primary code: {c} ({d})"
        for s in df["secondary_dx_codes"].dropna():
            for res in norm.normalize_secondary_list(s):
                assert not res.quality_flag.startswith("unmapped"), f"Unmapped secondary code: {res.raw}"
    # Legacy code check
    assert norm.normalize_code("A90").normalized_code == "A97.9"
    assert norm.normalize_code("A91").normalized_code == "A97.1"


def test_missing_data_and_lab_cleaning(raw_data):
    train, _, test = raw_data
    for df in (train, test):
        clean_df, stats = preprocess_dataframe(df)
        assert stats.hb_gl_converted > 0
        assert stats.wbc_ul_converted > 0
        assert clean_df["hb_g_dl"].dropna().max() <= 30.0
        assert clean_df["wbc_10e9_l"].dropna().max() <= 200.0
        assert clean_df["sodium_mmol_l"].dropna().min() >= 25.0
        assert "albumin_g_dl_is_missing" in clean_df.columns
        assert clean_df["followup_scheduled_clean"].isna().sum() == 0


def test_conservative_duplicate_detection(raw_data):
    train, _, test = raw_data
    clean_tr, _ = preprocess_dataframe(train)
    dedup_tr, cands_tr = detect_same_stay_duplicates(clean_tr)
    assert len(cands_tr) > 100
    assert all(c.confidence in ("HIGH", "MEDIUM") for c in cands_tr)

    # Synthetic negative test: two patients with identical stay/dx/age but conflicting labs must NOT merge
    synth = pd.DataFrame([
        {
            "encounter_id": "E1", "patient_id": "P1", "admit_date": "2024-01-01",
            "discharge_date": "2024-01-05", "sex": "M", "department": "General Medicine",
            "primary_dx_norm": "I50.0", "age": 65, "hb_g_dl": 12.0, "creatinine_mg_dl": 1.0,
            "n_discharge_medications": 5, "discharge_disposition": "Home", "admission_type": "Emergency",
        },
        {
            "encounter_id": "E2", "patient_id": "P2", "admit_date": "2024-01-01",
            "discharge_date": "2024-01-05", "sex": "M", "department": "General Medicine",
            "primary_dx_norm": "I50.0", "age": 65, "hb_g_dl": 8.5, "creatinine_mg_dl": 3.2,
            "n_discharge_medications": 5, "discharge_disposition": "Home", "admission_type": "Emergency",
        },
    ])
    out_synth, cands_synth = detect_same_stay_duplicates(synth)
    assert len(cands_synth) == 0
    assert out_synth["entity_patient_id"].nunique() == 2


def test_patient_separated_and_temporal_leakage_prevention(raw_data):
    train, _, _ = raw_data
    clean_tr, _ = preprocess_dataframe(train)
    dedup_tr, _ = detect_same_stay_duplicates(clean_tr)

    # Entity-grouped OOF has 0 entity overlap across folds
    folds = make_grouped_oof_folds(dedup_tr, group_col="entity_patient_id", n_folds=5, seed=7)
    for f in range(5):
        e_tr = set(dedup_tr.loc[folds != f, "entity_patient_id"])
        e_va = set(dedup_tr.loc[folds == f, "entity_patient_id"])
        assert len(e_tr.intersection(e_va)) == 0

    # Strict temporal split with 30-day outcome buffer and protected holdout
    split = make_strict_temporal_holdout_split(dedup_tr)
    assert split.holdout_df is not None
    assert split.fit_df["discharge_date"].max() <= "2024-11-02"
    assert split.val_df["discharge_date"].min() >= "2024-12-02"
    assert split.val_df["discharge_date"].max() < "2025-03-03"
    assert split.holdout_df["discharge_date"].min() >= "2025-03-03"

    e_fit = set(split.fit_df["entity_patient_id"])
    e_val = set(split.val_df["entity_patient_id"])
    e_hold = set(split.holdout_df["entity_patient_id"])
    assert len(e_fit & e_val) == 0
    assert len(e_fit & e_hold) == 0
    assert len(e_val & e_hold) == 0


def test_feature_availability_guard():
    with pytest.raises(ExperimentConfigError):
        ExperimentSpec(name="bad", model_family="logreg", feature_cols=["age", "unplanned_30d"])
    with pytest.raises(ExperimentConfigError):
        assert_no_leakage_features(["age", "readmission_type"])
    spec = ExperimentSpec(name="ok", model_family="logreg", feature_cols=["age", "hb_g_dl"])
    assert spec.seed == 42


def test_deterministic_execution(raw_data):
    train, _, _ = raw_data
    clean_tr, _ = preprocess_dataframe(train)
    dedup_tr, _ = detect_same_stay_duplicates(clean_tr)
    f1 = make_grouped_oof_folds(dedup_tr, seed=7)
    f2 = make_grouped_oof_folds(dedup_tr, seed=7)
    assert np.array_equal(f1, f2)


def test_prediction_format_and_official_evaluator_compatibility(raw_data):
    _, _, test = raw_data
    sub_path = PATHS.submission_csv
    assert sub_path.exists(), f"Missing submission file at {sub_path}"

    pack_dir = str(PATHS.pack_dir)
    if pack_dir not in sys.path:
        sys.path.insert(0, pack_dir)
    import evaluate as official_evaluate  # type: ignore

    sub = official_evaluate.load_submission(str(sub_path))
    assert len(sub) == len(test)
    assert set(sub["encounter_id"]) == set(test["encounter_id"])
    assert sub["risk_score"].between(0.0, 1.0).all()

    # Verify weekly capacity tie-breaking in official evaluator
    y = np.array([1, 0, 1, 0])
    s = np.array([0.9, 0.5, 0.5, 0.1])
    w = official_evaluate.expected_hits_top_k(y, s, k=2)
    assert np.isclose(w.sum(), 2.0)
    assert np.isclose(w[0], 1.0)
    assert np.isclose(w[1], 0.5)
    assert np.isclose(w[2], 0.5)
