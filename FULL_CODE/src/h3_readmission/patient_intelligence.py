"""Unified Patient Intelligence Layer & Faithful Production Explanations for H3."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd
import shap

from h3_readmission.engine import ProductionReadmissionEngine
from h3_readmission.interventions import InterventionRecommendation, recommend_interventions
from h3_readmission.preprocessing import LAB_COLS
from h3_readmission.safety import SafetyAssessment, assess_clinical_safety


def _humanize_feature(feat_name: str, feat_row: pd.Series) -> str:
    val = feat_row.get(feat_name)
    if feat_name == "primary_dx_cat3":
        return f"Primary diagnosis category: {val} ({feat_row.get('primary_dx_norm', val)})"
    if feat_name == "primary_dx_chapter":
        return f"ICD-10 chapter: {val}"
    if feat_name == "followup_scheduled_clean":
        if str(val) == "N":
            return "Follow-up appointment: Not scheduled at discharge"
        if str(val) == "Y":
            return "Follow-up appointment: Scheduled"
        return "Follow-up appointment: Not recorded (missing)"
    if feat_name == "is_lama_dama":
        return "Discharge disposition: Left against medical advice (LAMA/DAMA)" if int(val) == 1 else "Discharge disposition: Standard (non-LAMA)"
    if feat_name == "prior_admissions_6m":
        return f"Prior inpatient admissions in past 6 months: {int(val)}"
    if feat_name == "prior_admissions_12m":
        return f"Prior inpatient admissions in past 12 months: {int(val)}"
    if feat_name == "prior_ed_visits_12m":
        return f"Prior ED visits in past 12 months: {int(val)}"
    if feat_name == "n_discharge_medications":
        return f"Discharge medications prescribed: {int(val)}"
    if feat_name == "length_of_stay_days":
        return f"Length of stay: {int(val)} days"
    if feat_name == "department":
        return f"Discharging department: {val}"
    if feat_name == "age":
        return f"Recorded age: {int(val)} years"
    if feat_name in LAB_COLS:
        if pd.isna(val):
            return f"{feat_name}: Not ordered / missing"
        return f"{feat_name}: {float(val):.2f}"
    if feat_name.endswith("_is_missing"):
        base = feat_name.replace("_is_missing", "")
        return f"{base} missingness indicator: {'Missing' if int(val) == 1 else 'Present'}"
    return f"{feat_name}: {val}"


@dataclass
class PatientIntelligenceRecord:
    encounter_id: str
    patient_id: str
    admit_date: str
    discharge_date: str
    discharge_week_start: str
    source_observations: dict[str, Any]
    cleaned_values: dict[str, Any]
    inferred_attributes: dict[str, Any]
    model_predictions: dict[str, Any]
    explanations: dict[str, Any]
    safety: dict[str, Any]
    interventions: list[dict[str, Any]]
    workflow_status: str = "pending_review"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_patient_intelligence_batch(
    engine: ProductionReadmissionEngine,
    raw_df: pd.DataFrame,
    cfg: dict[str, Any] | None = None,
    harmonize_duplicates: bool = True,
    compute_shap: bool = True,
    top_k_drivers: int = 5,
) -> tuple[list[PatientIntelligenceRecord], pd.DataFrame, list[dict[str, Any]]]:
    """Build unified PatientIntelligenceRecord objects + global SHAP importance for a batch."""
    feat_df, _ = engine.validate_and_prepare(raw_df)
    preds_df = engine.predict_batch(raw_df, harmonize_duplicates=harmonize_duplicates)

    # Compute raw vs calibrated unharmonized probabilities to track harmonization delta transparently
    comp = engine.components[0]
    model_wrapper = comp["model"]
    X_prep = model_wrapper._prepare_X(feat_df, fit=False)

    shap_vals = None
    global_importance: list[dict[str, Any]] = []
    if compute_shap:
        explainer = shap.TreeExplainer(model_wrapper.model)
        sv = explainer.shap_values(X_prep)
        if isinstance(sv, list):
            sv = sv[1]
        shap_vals = sv
        mean_abs = np.abs(sv).mean(axis=0)
        top_g = np.argsort(-mean_abs)[:15]
        global_importance = [
            {"feature": str(X_prep.columns[i]), "mean_abs_shap_log_odds": round(float(mean_abs[i]), 5)}
            for i in top_g
        ]

    # Pre-calibration unharmonized probabilities for delta transparency
    from h3_readmission.phase2_calibration import apply_calibrator
    p_raw_all = np.clip(model_wrapper.predict_proba(feat_df)[:, 1], 0.0, 1.0)
    p_cal_unharm = apply_calibrator(comp["calibrator"], p_raw_all)

    staff_cfg = (cfg or {}).get("staff", {}).get("roles", {})
    pharm_avail = bool(staff_cfg.get("pharmacist", {}).get("available", True))

    records: list[PatientIntelligenceRecord] = []
    for i in range(len(feat_df)):
        raw_row = raw_df.iloc[i]
        feat_row = feat_df.iloc[i]
        pred_row = preds_df.iloc[i]

        cal_unharm_i = float(p_cal_unharm[i])
        final_prob_i = float(pred_row["risk_score"])
        harm_delta = round(final_prob_i - cal_unharm_i, 6)

        safety_res: SafetyAssessment = assess_clinical_safety(feat_row, cfg=cfg)
        recs: list[InterventionRecommendation] = recommend_interventions(
            feat_row, calibrated_risk=final_prob_i, pharmacist_available=pharm_avail
        )

        # Build structured 4-part explanation
        observed_facts = [
            f"Primary diagnosis: {feat_row['primary_dx_norm']} ({feat_row['primary_dx_chapter']})",
            f"Department: {feat_row['department']} | Admission: {feat_row['admission_type']} | Stay: {int(feat_row['length_of_stay_days'])} days",
            f"Discharge disposition: {feat_row['discharge_disposition']} | Follow-up: {feat_row['followup_scheduled_clean']}",
            f"Medications at discharge: {int(feat_row['n_discharge_medications'])} | Prior admissions (6m/12m): {int(feat_row['prior_admissions_6m'])}/{int(feat_row['prior_admissions_12m'])}",
        ]

        pos_contribs, neg_contribs = [], []
        if shap_vals is not None:
            sv_i = shap_vals[i]
            for j in np.argsort(-sv_i):
                if sv_i[j] > 0 and len(pos_contribs) < top_k_drivers:
                    fname = str(X_prep.columns[j])
                    pos_contribs.append({
                        "feature": fname,
                        "readable": _humanize_feature(fname, feat_row),
                        "shap_log_odds_raw_model": round(float(sv_i[j]), 4),
                    })
            for j in np.argsort(sv_i):
                if sv_i[j] < 0 and len(neg_contribs) < 3:
                    fname = str(X_prep.columns[j])
                    neg_contribs.append({
                        "feature": fname,
                        "readable": _humanize_feature(fname, feat_row),
                        "shap_log_odds_raw_model": round(float(sv_i[j]), 4),
                    })

        harm_note = None
        if abs(harm_delta) > 1e-6:
            harm_note = (
                f"Calibrated individual probability ({cal_unharm_i:.4f}) was averaged with a HIGH-confidence "
                f"duplicate registration ({feat_row['entity_patient_id']}) to yield {final_prob_i:.4f} (delta {harm_delta:+.4f})."
            )

        explanations = {
            "observed_patient_facts": observed_facts,
            "model_associated_risk_contributors": {
                "space_note": "TreeSHAP values are in raw uncalibrated CatBoost log-odds space; final risk_score applies index-prior intercept calibration.",
                "risk_increasing": pos_contribs,
                "protective": neg_contribs,
                "duplicate_harmonization_note": harm_note,
                "causal_disclaimer": "Statistical associations from historical synthetic data; do not prove causality or constitute medical diagnosis.",
            },
            "missing_or_uncertain_information": safety_res.missing_critical_info + safety_res.data_quality_warnings,
            "possible_care_coordination_opportunities": [
                f"[{'PRIMARY' if r.is_primary else 'SECONDARY'}] {r.category} ({r.responsible_role}): {r.reason}"
                for r in recs
            ],
        }

        records.append(PatientIntelligenceRecord(
            encounter_id=str(feat_row["encounter_id"]),
            patient_id=str(feat_row["patient_id"]),
            admit_date=str(feat_row["admit_date"]),
            discharge_date=str(feat_row["discharge_date"]),
            discharge_week_start=str(feat_row["discharge_week_start"]),
            source_observations={
                "age": int(raw_row["age"]),
                "sex": str(raw_row["sex"]),
                "payer_type": str(raw_row["payer_type"]),
                "primary_dx_code_raw": str(raw_row["primary_dx_code"]),
                "followup_scheduled_raw": None if pd.isna(raw_row["followup_scheduled"]) else str(raw_row["followup_scheduled"]),
            },
            cleaned_values={
                "primary_dx_norm": str(feat_row["primary_dx_norm"]),
                "primary_dx_cat3": str(feat_row["primary_dx_cat3"]),
                "primary_dx_chapter": str(feat_row["primary_dx_chapter"]),
                "followup_scheduled_clean": str(feat_row["followup_scheduled_clean"]),
                "n_discharge_medications": int(feat_row["n_discharge_medications"]),
                "prior_admissions_6m": int(feat_row["prior_admissions_6m"]),
                "prior_admissions_12m": int(feat_row["prior_admissions_12m"]),
            },
            inferred_attributes={
                "entity_patient_id": str(feat_row["entity_patient_id"]),
                "duplicate_confidence": str(feat_row["suspected_duplicate_confidence"]),
                "standalone_single_inference_limitation": "Single-encounter API calls lack batch duplicate context.",
            },
            model_predictions={
                "model_version": engine.version,
                "raw_risk_score": round(float(p_raw_all[i]), 6),
                "calibrated_unharmonized_score": round(cal_unharm_i, 6),
                "calibrated_risk_score": final_prob_i,
                "harmonization_delta": harm_delta,
            },
            explanations=explanations,
            safety=safety_res.to_dict(),
            interventions=[r.to_dict() for r in recs],
        ))

    return records, preds_df, global_importance
