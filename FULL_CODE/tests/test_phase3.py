"""Automated Phase 3 tests covering CDS intelligence, explanations, prioritization, safety, workflow, impact, and PDF/CSV."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from h3_readmission.call_list import export_monday_morning_call_list
from h3_readmission.cds_config import load_cds_config
from h3_readmission.config import get_paths
from h3_readmission.engine import ProductionReadmissionEngine
from h3_readmission.impact_and_fairness import estimate_scenario_impact
from h3_readmission.interventions import recommend_interventions
from h3_readmission.patient_intelligence import build_patient_intelligence_batch
from h3_readmission.phase3_verify_gate import run_production_verification_gate
from h3_readmission.prioritization import build_operational_weekly_call_list, select_official_top_k_encounters
from h3_readmission.safety import assess_clinical_safety
from h3_readmission.workflow import CareWorkflowStore, InvalidTransitionError

PATHS = get_paths()
PROD_DIR = PATHS.project_root / "models" / "production"


def test_phase3_production_verification_gate():
    rep = run_production_verification_gate(PATHS)
    assert rep["checksum_verified"] is True
    assert rep["feature_schema_exact_match"] is True
    assert rep["reload_determinism_ok"] is True
    assert rep["submission_csv_matches_recomputed"] is True
    assert rep["single_vs_unharmonized_batch_ok"] is True
    assert rep["production_robustness_ok"] is True


def test_patient_intelligence_and_explanation_fidelity():
    cfg = load_cds_config()
    engine = ProductionReadmissionEngine.load(PROD_DIR, icd10_csv=PATHS.icd10_csv)
    raw_test = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str, "patient_id": str}).head(30)
    recs, _, global_shap = build_patient_intelligence_batch(engine, raw_test, cfg=cfg, compute_shap=True)

    assert len(recs) == 30
    assert len(global_shap) == 15
    r0 = recs[0]
    assert "observed_patient_facts" in r0.explanations
    assert "model_associated_risk_contributors" in r0.explanations
    assert "missing_or_uncertain_information" in r0.explanations
    assert "possible_care_coordination_opportunities" in r0.explanations
    assert "raw uncalibrated CatBoost log-odds space" in r0.explanations["model_associated_risk_contributors"]["space_note"]
    assert "do not prove causality" in r0.explanations["model_associated_risk_contributors"]["causal_disclaimer"]


def test_operational_prioritization_dups_ties_undersized_and_capacity():
    cfg = load_cds_config()
    engine = ProductionReadmissionEngine.load(PROD_DIR, icd10_csv=PATHS.icd10_csv)
    raw = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str, "patient_id": str}).head(10).copy()
    # Force all 10 into same week, and make row 1 a HIGH-conf duplicate of row 0
    raw["discharge_date"] = "2025-11-24"
    raw.loc[1] = raw.loc[0]
    raw.loc[1, "encounter_id"] = "IPD-DUPTEST1"
    raw.loc[1, "patient_id"] = "UHID-DUPTEST1"
    raw.loc[1, "age"] = int(raw.loc[0, "age"]) + 1

    recs, preds_df, _ = build_patient_intelligence_batch(engine, raw, cfg=cfg, compute_shap=False)
    wk = recs[0].discharge_week_start

    # Operational mode collapses HIGH duplicate -> 9 unique entities, handles undersized cohort (<50) gracefully
    op_50 = build_operational_weekly_call_list(recs, wk, capacity=50, cfg=cfg)
    assert op_50["n_week_encounters"] == 10
    assert op_50["n_unique_entities"] == 9
    assert len(op_50["selected"]) == 9

    # Capacity change K=5
    op_5 = build_operational_weekly_call_list(recs, wk, capacity=5, cfg=cfg)
    assert len(op_5["selected"]) == 5
    assert len(op_5["waitlist"]) == 4

    # Empty week returns 0 gracefully
    op_empty = build_operational_weekly_call_list(recs, "2099-01-01", capacity=50, cfg=cfg)
    assert len(op_empty["selected"]) == 0

    # Official top-K keeps encounters separate
    off_top = select_official_top_k_encounters(preds_df.assign(discharge_week_start=wk), k=10)
    assert len(off_top) == 10


def test_intervention_rules_safety_and_missing_info():
    # Low risk patient with critical lab + missing follow-up must still trigger safety & verification
    row = pd.Series({
        "n_discharge_medications": 10,
        "prior_admissions_6m": 3,
        "is_lama_dama": 0,
        "followup_scheduled_clean": "UNKNOWN",
        "age": 68,
        "comorbidity_count_major": 2,
        "comorb_heart_failure": 1,
        "comorb_ckd": 0,
        "creatinine_ambiguous_flag": 1,
        "hb_g_dl": 6.5,
        "potassium_mmol_l": 5.8,
        "sodium_mmol_l": 135.0,
        "creatinine_mg_dl": np.nan,
        "hb_g_dl_is_missing": 0,
        "creatinine_mg_dl_is_missing": 1,
        "albumin_g_dl_is_missing": 1,
        "sodium_mmol_l_is_missing": 0,
        "potassium_mmol_l_is_missing": 0,
        "suspected_duplicate_confidence": "MEDIUM",
    })
    safety = assess_clinical_safety(row)
    assert safety.requires_clinician_escalation is True
    assert len(safety.escalation_reasons) >= 2
    assert safety.uncertain_duplicate_warning is not None
    assert "followup_scheduled not recorded" in safety.missing_critical_info

    recs_pharm = recommend_interventions(row, calibrated_risk=0.05, pharmacist_available=True)
    assert all(r.requires_human_review for r in recs_pharm)
    assert any(r.category == "Pharmacist medication reconciliation" and r.responsible_role == "pharmacist" for r in recs_pharm)
    # Missing follow-up must trigger clarification/verification, NOT claim no appointment exists
    assert any(r.rule_id == "RULE-INT-004" for r in recs_pharm)

    # Pharmacist unavailable defers pharmacist-specific med rec rather than reassigning to nurse
    recs_nopharm = recommend_interventions(row, calibrated_risk=0.05, pharmacist_available=False)
    pharm_rec = next(r for r in recs_nopharm if r.rule_id == "RULE-INT-002")
    assert pharm_rec.responsible_role == "pharmacist"
    assert pharm_rec.deferred_reason is not None and "deferred" in pharm_rec.deferred_reason.lower()


def test_persistent_workflow_and_tamper_evident_audit_log(tmp_path):
    db_path = tmp_path / "test_workflow.db"
    store = CareWorkflowStore(db_path)
    case = store.register_case("IPD-1", "ENT-1", "2025-11-24", assigned_staff="Nurse-1")
    cid = case["case_id"]
    assert case["status"] == "pending_review"

    store.transition(cid, "approved", actor="Dr. Rao", recommendation_approved=True)
    store.transition(cid, "assigned", actor="Coordinator", assigned_staff="Pharmacist-1")
    store.reassign_staff(cid, "Nurse-2", actor="Coordinator", reason="Pharmacist unavailable")
    store.transition(cid, "contact_attempted", actor="Nurse-2", note="Called patient")
    store.transition(cid, "contact_completed", actor="Nurse-2", note="Confirmed meds")
    store.transition(cid, "intervention_completed", actor="Nurse-2", note="Completed")

    with pytest.raises(InvalidTransitionError):
        store.transition(cid, "approved", actor="Nurse-2")

    hist = store.get_audit_history(cid)
    assert len(hist) == 7
    assert all(h["is_simulated"] == 1 for h in hist)
    assert store.verify_audit_chain() is True


def test_impact_arithmetic_no_double_counting_and_call_list_export(tmp_path):
    risks = np.array([0.20, 0.10, 0.30])  # sum = 0.60
    imp = estimate_scenario_impact(risks, contact_success_prob=0.5, relative_risk_reduction=0.2, scenario_name="test")
    assert np.isclose(imp["sum_calibrated_risk_expected_events"], 0.60)
    assert np.isclose(imp["estimated_readmissions_averted"], 0.06)

    # PDF + CSV export
    cfg = load_cds_config()
    engine = ProductionReadmissionEngine.load(PROD_DIR, icd10_csv=PATHS.icd10_csv)
    raw = pd.read_csv(PATHS.test_csv, dtype={"encounter_id": str, "patient_id": str}).head(15).copy()
    raw["discharge_date"] = "2025-11-24"
    recs, _, _ = build_patient_intelligence_batch(engine, raw, cfg=cfg, compute_shap=False)
    cl = build_operational_weekly_call_list(recs, recs[0].discharge_week_start, capacity=10, cfg=cfg)
    csv_p, pdf_p = export_monday_morning_call_list(cl, tmp_path / "cl.csv", tmp_path / "cl.pdf")
    assert csv_p.exists() and pdf_p.exists()
    assert len(pd.read_csv(csv_p)) == 10
    assert pdf_p.stat().st_size > 1000
