"""Unified Patient Intelligence Layer & Faithful Production Explanations for H3."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Mapping

import numpy as np
import pandas as pd
import shap

from h3_readmission.engine import ProductionReadmissionEngine
from h3_readmission.interventions import InterventionRecommendation, recommend_interventions
from h3_readmission.safety import SafetyAssessment, assess_clinical_safety

_LAB_LABELS = {
    "hb_g_dl": ("Haemoglobin", "g/dL"),
    "creatinine_mg_dl": ("Serum creatinine", "mg/dL"),
    "sodium_mmol_l": ("Serum sodium", "mmol/L"),
    "potassium_mmol_l": ("Serum potassium", "mmol/L"),
    "albumin_g_dl": ("Serum albumin", "g/dL"),
    "hba1c_pct": ("HbA1c", "%"),
    "wbc_10e9_l": ("White cell count", "x10^9/L"),
}

_BINARY_CLINICAL_MAP = {
    "is_emergency": ("Emergency admission", "Elective admission"),
    "is_lama_dama": ("Left against medical advice (LAMA/DAMA)", "Standard discharge disposition"),
    "is_no_followup": ("Follow-up appointment not scheduled", "Follow-up status scheduled or missing"),
    "polypharmacy_8plus": ("High discharge medication burden (>=8 meds)", "Under 8 discharge medications"),
    "high_polypharmacy_10plus": ("Severe polypharmacy (>=10 discharge meds)", "Under 10 discharge medications"),
    "long_stay_flag": ("Extended hospital stay (>=7 days)", "Hospital stay under 7 days"),
    "has_prior_admission": ("History of prior inpatient admission", "No prior admission date on record"),
    "recent_readmission_30d_flag": ("Readmitted within 30 days of earlier discharge", "No recorded discharge within past 30 days"),
    "recent_readmission_90d_flag": ("Discharged from prior stay within 90 days", "No recorded discharge within past 90 days"),
    "is_planned_chemo_or_dialysis_dx": ("Planned chemo/dialysis diagnostic category", "Non-chemo/dialysis primary diagnosis"),
    "comorb_heart_failure": ("Recorded heart failure diagnosis", "No heart failure code recorded"),
    "comorb_ckd": ("Recorded chronic kidney disease diagnosis", "No CKD code recorded"),
    "comorb_copd_asthma": ("Recorded COPD/asthma diagnosis", "No COPD/asthma code recorded"),
    "comorb_diabetes": ("Recorded diabetes diagnosis", "No diabetes code recorded"),
    "comorb_liver_cirrhosis": ("Recorded liver cirrhosis diagnosis", "No liver cirrhosis code recorded"),
    "comorb_sepsis": ("Recorded sepsis diagnosis", "No sepsis code recorded"),
    "comorb_stroke": ("Recorded stroke diagnosis", "No stroke code recorded"),
    "comorb_malignancy": ("Recorded malignancy diagnosis", "No malignancy code recorded"),
    "comorb_anaemia": ("Recorded anaemia diagnosis", "No anaemia code recorded"),
    "comorb_electrolyte_disorder": ("Recorded electrolyte disorder diagnosis", "No electrolyte disorder code recorded"),
    "has_procedures": ("Inpatient procedures performed", "No procedures recorded"),
    "proc_dialysis": ("Dialysis procedure during stay", "No dialysis procedure recorded"),
    "proc_transfusion": ("Blood transfusion during stay", "No transfusion recorded"),
    "proc_icu_or_ventilation": ("ICU/ventilation/central-line support", "No ICU/ventilation procedure recorded"),
    "proc_surgery": ("Surgical procedure during stay", "No surgical procedure recorded"),
    "proc_oxygen": ("Supplemental oxygen therapy during stay", "No oxygen therapy recorded"),
    "anaemia_hb_lt_10": ("Low haemoglobin (<10 g/dL)", "Haemoglobin >=10 g/dL or missing"),
    "severe_anaemia_hb_lt_8": ("Severe anaemia (<8 g/dL)", "Haemoglobin >=8 g/dL or missing"),
    "renal_cr_gt_1_5": ("Elevated creatinine (>1.5 mg/dL)", "Creatinine <=1.5 mg/dL or missing"),
    "severe_renal_cr_gt_3_0": ("Severely elevated creatinine (>3.0 mg/dL)", "Creatinine <=3.0 mg/dL or missing"),
    "hyponatraemia_na_lt_135": ("Low sodium (<135 mmol/L)", "Sodium >=135 mmol/L or missing"),
    "hyperkalaemia_k_gt_5_0": ("Elevated potassium (>5.0 mmol/L)", "Potassium <=5.0 mmol/L or missing"),
    "hypokalaemia_k_lt_3_5": ("Low potassium (<3.5 mmol/L)", "Potassium >=3.5 mmol/L or missing"),
    "hypoalbuminaemia_alb_lt_3_0": ("Low serum albumin (<3.0 g/dL)", "Albumin >=3.0 g/dL or missing"),
    "leukocytosis_wbc_gt_11": ("Elevated WBC (>11 x10^9/L)", "WBC <=11 or missing"),
    "poor_glycaemic_hba1c_ge_8": ("Elevated HbA1c (>=8.0%)", "HbA1c <8.0% or missing"),
}


def _humanize_feature(feat_name: str, feat_row: pd.Series) -> str:
    """Translate engineered or raw feature names into plain-English text using original recorded values."""
    val = feat_row.get(feat_name)
    meds = int(feat_row.get("n_discharge_medications", 0) or 0)
    p6 = int(feat_row.get("prior_admissions_6m", 0) or 0)
    p12 = int(feat_row.get("prior_admissions_12m", 0) or 0)
    ped = int(feat_row.get("prior_ed_visits_12m", 0) or 0)
    los = int(feat_row.get("length_of_stay_days", 1) or 1)
    fu = str(feat_row.get("followup_scheduled_clean", "UNKNOWN"))
    dsl = feat_row.get("days_since_last_discharge")

    if feat_name == "primary_dx_cat3":
        return f"Primary diagnosis {feat_row.get('primary_dx_norm', val)}"
    if feat_name == "primary_dx_chapter":
        return f"Diagnosis group: {val}"
    if feat_name == "followup_scheduled_clean":
        if fu == "N":
            return "No follow-up appointment scheduled"
        if fu == "Y":
            return "Follow-up appointment scheduled"
        return "Follow-up appointment status not recorded"
    if feat_name in ("followup_scheduled_is_missing",):
        return "Follow-up appointment status not recorded" if int(val or 0) == 1 else f"Follow-up recorded ({fu})"
    if feat_name in ("n_discharge_medications", "polypharmacy_8plus", "high_polypharmacy_10plus"):
        return f"{meds} discharge medications prescribed"
    if feat_name in ("prior_admissions_6m", "prior_admissions_12m", "prior_admissions_prev_6m_to_12m", "prior_admissions_6m_to_12m_ratio"):
        return f"{p6} prior admission(s) in 6m ({p12} in 12m)"
    if feat_name == "prior_ed_visits_12m":
        return f"{ped} prior ED visit(s) in 12m"
    if feat_name == "total_prior_visits_12m":
        return f"{p12} prior admission(s) and {ped} ED visit(s) in 12m"
    if feat_name in ("length_of_stay_days", "los_log1p"):
        return f"{los}-day hospital stay"
    if feat_name in ("days_since_last_discharge_capped_365", "days_since_last_discharge_log1p", "days_since_last_discharge_bucket"):
        if pd.isna(dsl):
            return "No earlier discharge date on record"
        return f"Last discharged {int(float(dsl))} days ago"
    if feat_name == "days_since_last_discharge_is_missing":
        return "No earlier discharge date recorded" if int(val or 0) == 1 else f"Last discharged {int(float(dsl))} days ago"
    if feat_name == "meds_x_prior_admit":
        return f"{meds} discharge medications with {p6} prior admission(s) in 6m"
    if feat_name == "polypharmacy_x_no_followup":
        fu_txt = "no follow-up scheduled" if fu == "N" else f"follow-up {fu}"
        return f"{meds} medications with {fu_txt}"
    if feat_name == "lama_x_prior_admit":
        return f"LAMA/DAMA discharge with {p6} prior admission(s) in 6m"
    if feat_name == "chronic_x_recurrent":
        return f"{int(feat_row.get('comorbidity_count_major', 0) or 0)} chronic condition(s) and {p12} prior admission(s)"
    if feat_name == "hf_or_ckd_x_electrolyte":
        return "Heart failure/CKD recorded alongside electrolyte abnormality"
    if feat_name == "elderly_x_polypharmacy":
        return f"Age {int(feat_row.get('age', 0) or 0)} yrs with {meds} discharge medications"
    if feat_name == "comorbidity_count_major":
        return f"{int(val or 0)} major recorded chronic condition(s)"
    if feat_name == "n_secondary_dx":
        return f"{int(val or 0)} secondary diagnosis code(s)"
    if feat_name == "secondary_dx_codes_is_missing":
        return "No secondary diagnoses recorded" if int(val or 0) == 1 else f"{int(feat_row.get('n_secondary_dx', 0) or 0)} secondary diagnoses"
    if feat_name == "n_procedures":
        return f"{int(val or 0)} inpatient procedure(s)"
    if feat_name == "procedures_is_missing":
        return "No inpatient procedures recorded" if int(val or 0) == 1 else f"{int(feat_row.get('n_procedures', 0) or 0)} procedures"
    if feat_name == "n_labs_ordered":
        return f"{int(val or 0)} discharge lab panel(s) recorded"
    if feat_name == "n_abnormal_labs":
        return f"{int(val or 0)} abnormal discharge lab value(s)"
    if feat_name == "department":
        return f"Discharging ward: {val}"
    if feat_name == "discharge_disposition":
        return f"Discharge disposition: {val}"
    if feat_name == "admission_type":
        return f"Admission type: {val}"
    if feat_name == "payer_type":
        return f"Payer category: {val}"
    if feat_name == "sex":
        return f"Recorded sex: {val}"
    if feat_name == "age":
        return f"Recorded age: {int(val or 0)} years"
    if feat_name in _LAB_LABELS:
        lbl, unit = _LAB_LABELS[feat_name]
        if pd.isna(val):
            return f"{lbl}: Not ordered / missing"
        return f"{lbl}: {float(val):.2f} {unit}"
    if feat_name == "creatinine_log1p":
        cr = feat_row.get("creatinine_mg_dl")
        return "Serum creatinine: Missing / ambiguous" if pd.isna(cr) else f"Serum creatinine: {float(cr):.2f} mg/dL"
    if feat_name == "wbc_log1p":
        wbc = feat_row.get("wbc_10e9_l")
        return "White cell count: Missing" if pd.isna(wbc) else f"White cell count: {float(wbc):.2f} x10^9/L"
    if feat_name.endswith("_is_missing"):
        base = feat_name.replace("_is_missing", "")
        lbl = _LAB_LABELS.get(base, (base.replace("_", " "), ""))[0]
        return f"{lbl}: Not ordered / missing" if int(val or 0) == 1 else f"{lbl} recorded"
    if feat_name.endswith("_unit_error_flag") or feat_name == "creatinine_ambiguous_flag":
        return "Lab unit anomaly flagged/normalized at intake" if int(val or 0) == 1 else "Standard lab units recorded"
    if feat_name in _BINARY_CLINICAL_MAP:
        pos_msg, neg_msg = _BINARY_CLINICAL_MAP[feat_name]
        return pos_msg if int(val or 0) == 1 else neg_msg
    return f"{feat_name.replace('_', ' ')}: {val}"


def format_actionable_driver_summary(feat_row: pd.Series, pos_contribs: list[dict[str, Any]]) -> str:
    """Build nurse-actionable driver text combining positive model SHAP drivers with core discharge facts."""
    seen: set[str] = set()
    parts: list[str] = []

    # Prioritize actionable positive model associations first (already plain-English with original values)
    actionable_priority = (
        "n_discharge_medications",
        "polypharmacy_8plus",
        "high_polypharmacy_10plus",
        "meds_x_prior_admit",
        "polypharmacy_x_no_followup",
        "is_no_followup",
        "followup_scheduled_clean",
        "followup_scheduled_is_missing",
        "prior_admissions_6m",
        "prior_admissions_12m",
        "total_prior_visits_12m",
        "recent_readmission_30d_flag",
        "recent_readmission_90d_flag",
        "is_lama_dama",
        "discharge_disposition",
        "comorb_heart_failure",
        "comorb_ckd",
        "n_abnormal_labs",
        "hb_g_dl",
        "creatinine_mg_dl",
        "albumin_g_dl",
        "primary_dx_cat3",
    )
    ordered_pos = sorted(
        pos_contribs,
        key=lambda p: (
            0 if p["feature"] in actionable_priority else 1,
            -float(p.get("shap_log_odds_raw_model", 0.0)),
        ),
    )
    for item in ordered_pos:
        txt = str(item.get("readable", "")).strip()
        low = txt.lower()
        # Deduplicate semantically overlapping feature explanations (e.g. discharge_disposition vs is_lama_dama)
        is_dup_concept = (
            ("lama/dama" in low and any("lama/dama" in s for s in seen))
            or ("follow-up" in low and any("follow-up" in s for s in seen))
            or ("medications" in low and any("medications" in s for s in seen))
            or ("prior admission" in low and any("prior admission" in s for s in seen))
        )
        if txt and low not in seen and not is_dup_concept:
            seen.add(low)
            parts.append(txt)
        if len(parts) >= 3:
            break

    # Explicitly surface elevated meds, prior admissions, or unscheduled follow-up if not yet included
    meds = int(feat_row.get("n_discharge_medications", 0) or 0)
    p6 = int(feat_row.get("prior_admissions_6m", 0) or 0)
    fu = str(feat_row.get("followup_scheduled_clean", "UNKNOWN"))
    joined_lower = " | ".join(parts).lower()

    if meds >= 5 and "medication" not in joined_lower:
        parts.append(f"{meds} medications")
    if p6 >= 1 and "prior admission" not in joined_lower and "discharged" not in joined_lower:
        parts.append(f"{p6} prior admit(s) in 6m")
    if fu == "N" and "follow-up" not in joined_lower:
        parts.append("no follow-up scheduled")
    elif fu == "UNKNOWN" and "follow-up" not in joined_lower:
        parts.append("follow-up unrecorded")

    if not parts:
        return (
            f"Dx {feat_row.get('primary_dx_norm', 'N/A')}; {meds} meds; "
            f"{p6} prior admits (6m); follow-up {fu}"
        )
    return "; ".join(parts[:4])


_MILD_FEBRILE_DX_PREFIXES = ("B34", "R50", "A01", "J06", "B50", "B51", "B54", "A09", "K29", "J00", "J02")
_SURGICAL_DX_PREFIXES = ("T81", "K35", "K80", "K81", "O82", "O85", "O86", "S72", "S82", "S42")


def classify_clinical_risk_category(
    feat_row: Mapping[str, Any],
    raw_row: Mapping[str, Any],
    calibrated_risk_score: float,
) -> dict[str, Any]:
    """Stratify encounter into Operation/Surgical, Complex Medical, or Mild/Febrile category.

    Clearly distinguishes operative/surgical and major organ discharges from mild febrile
    presentations without overwriting frozen calibrated ML probabilities.
    """
    dept = str(raw_row.get("department") or feat_row.get("department") or "")
    dept_low = dept.lower()
    procs = str(raw_row.get("procedures") or "").strip()
    procs_low = procs.lower()
    dx_norm = str(feat_row.get("primary_dx_norm") or raw_row.get("primary_dx_code") or "").upper()
    dx_cat3 = str(feat_row.get("primary_dx_cat3") or dx_norm[:3]).upper()
    meds = int(feat_row.get("n_discharge_medications", 0) or 0)
    p6 = int(feat_row.get("prior_admissions_6m", 0) or 0)

    is_surgical_proc = int(feat_row.get("proc_surgery", 0) or 0) == 1 or any(
        k in procs_low for k in ("surgery", "lapar", "appendic", "cholecyst", "fixation", "debridement", "caesarean", "lscs", "resection", "arthroplasty")
    )
    is_surgical_dept = any(k in dept_low for k in ("surg", "orthop")) or (
        "obstet" in dept_low and dx_cat3 in ("O82", "O85", "O86", "O72")
    )
    is_surgical_dx = dx_cat3 in _SURGICAL_DX_PREFIXES

    has_major_organ = any(
        int(feat_row.get(flag, 0) or 0) == 1
        for flag in ("comorb_sepsis", "comorb_stroke", "comorb_malignancy")
    ) or dx_cat3 in ("I50", "I21", "I61", "I63", "I64", "N18", "J44", "J18", "K75", "A41")

    if is_surgical_proc or is_surgical_dept or is_surgical_dx:
        evidence = []
        if is_surgical_proc and procs:
            evidence.append(f"recorded procedure '{procs}'")
        elif is_surgical_proc:
            evidence.append("recorded surgical procedure")
        if is_surgical_dept:
            evidence.append(f"surgical service ({dept})")
        if is_surgical_dx:
            evidence.append(f"operative/post-op code {dx_norm}")
        return {
            "category_code": "SURGICAL_OPERATION",
            "category_label": "Operation / Surgical Care",
            "category_rank": 1,
            "priority_tier_hint": "P1" if calibrated_risk_score >= 0.18 else "P2",
            "category_reason": f"Classified as Operation / Surgical ({', '.join(evidence)}); requires surgical wound, complication, and post-op follow-up tracking.",
        }

    is_mild_dx = dx_cat3 in _MILD_FEBRILE_DX_PREFIXES or "fever" in procs_low
    if is_mild_dx and not has_major_organ and p6 == 0 and meds < 6 and calibrated_risk_score < 0.20:
        return {
            "category_code": "MILD_FEBRILE_LOW_ACUITY",
            "category_label": "Mild / Febrile Low Acuity",
            "category_rank": 3,
            "priority_tier_hint": "P3",
            "category_reason": (
                f"Classified as Mild / Febrile ({dx_norm}, {dept or 'General Medicine'}) with no surgical procedure, "
                f"no recorded organ failure, and {calibrated_risk_score:.1%} discharge risk; standard care unless worsening symptoms appear."
            ),
        }

    if has_major_organ or calibrated_risk_score >= 0.12 or meds >= 5 or p6 >= 1:
        reasons = [f"primary code {dx_norm}", f"{meds} discharge meds"]
        if p6 >= 1:
            reasons.append(f"{p6} prior admit(s) in 6m")
        return {
            "category_code": "ACUTE_COMPLEX_MEDICAL",
            "category_label": "Complex Medical / Organ Acuity",
            "category_rank": 2,
            "priority_tier_hint": "P1" if calibrated_risk_score >= 0.25 else "P2",
            "category_reason": f"Classified as Complex Medical ({', '.join(reasons)}); prioritize medical follow-up or medication reconciliation over mild febrile discharges.",
        }

    return {
        "category_code": "MILD_FEBRILE_LOW_ACUITY",
        "category_label": "Mild / Low Acuity Recovery",
        "category_rank": 3,
        "priority_tier_hint": "P3",
        "category_reason": f"Uncomplicated non-surgical discharge ({dx_norm}, {calibrated_risk_score:.1%} discharge risk); lower priority than surgical or complex medical cohorts.",
    }


def build_ai_clinical_notes(
    *,
    calibrated_risk_score: float,
    raw_risk_score: float,
    model_version: str,
    calibration_method: str,
    pos_contribs: list[dict[str, Any]],
    neg_contribs: list[dict[str, Any]],
    observed_facts: list[str],
    clinical_risk_category: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Generate clear clinician-facing AI notes explaining why risk occurred and how it was processed."""
    band = "High" if calibrated_risk_score >= 0.25 else ("Moderate" if calibrated_risk_score >= 0.12 else "Low")
    top_driver = pos_contribs[0]["readable"] if pos_contribs else "Baseline clinical discharge profile"
    cat_label = (clinical_risk_category or {}).get("category_label", "General Clinical Care")

    risk_points: list[str] = []
    if clinical_risk_category and clinical_risk_category.get("category_reason"):
        risk_points.append(f"Clinical/Surgical Category ({cat_label}): {clinical_risk_category['category_reason']}")
    for p in pos_contribs[:4]:
        risk_points.append(
            f"Risk-increasing factor: {p['readable']} (TreeSHAP +{float(p.get('shap_log_odds_raw_model', 0.0)):.3f} raw log-odds)."
        )
    for n in neg_contribs[:2]:
        risk_points.append(
            f"Protective factor: {n['readable']} (TreeSHAP {float(n.get('shap_log_odds_raw_model', 0.0)):.3f} raw log-odds)."
        )

    pipeline_points = [
        "1. Intake & Feature Engineering: Validated discharge inputs into 95 clinical features (ICD-10 groups, surgical procedures, inpatient history, medication burden, and lab abnormality/missingness flags) without inventing missing values.",
        f"2. Calibrated ML Scoring ({model_version}): CatBoostClassifier computed raw score {raw_risk_score:.1%} and calibrated 30-day unplanned readmission probability to {calibrated_risk_score:.1%} via {calibration_method}.",
        f"3. Clinical Acuity Discrimination ({cat_label}): Explicitly separates Operation/Surgical and Complex Medical cases ahead of mild febrile discharges ({(clinical_risk_category or {}).get('priority_tier_hint', 'P2')} tier guidance).",
        "4. Explainability (TreeSHAP + Grounded AI Notes): Ranked individual risk-increasing and protective drivers using additive SHAP contributions mapped back to recorded discharge facts.",
        "5. Demographic Neutrality & 50-Call Triage: P1 (urgent call), P2 (scheduled follow-up), and P3 (no call / standard care) apply identical clinical rules regardless of sex or age (audited via GET /api/v1/fairness).",
    ]
    return {
        "summary_headline": f"{cat_label} · Calibrated 30-day risk: {calibrated_risk_score:.1%} ({band} band) — primary model driver: {top_driver}.",
        "clinical_risk_category": clinical_risk_category,
        "observed_facts": observed_facts,
        "risk_factor_points": risk_points,
        "processing_pipeline_points": pipeline_points,
        "demographic_bias_guardrail": (
            "No sex- or age-penalizing rules are used in prioritization, call-tier assignment, surgical category discrimination, or wearable recovery heuristics."
        ),
    }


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

    comp = engine.components[0]
    model_wrapper = comp["model"]
    X_prep = model_wrapper._prepare_X(feat_df, fit=False)

    shap_vals = None
    global_importance: list[dict[str, Any]] = []
    if compute_shap and len(feat_df) > 0:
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

    from h3_readmission.phase2_calibration import apply_calibrator

    p_raw_all = np.clip(model_wrapper.predict_proba(feat_df)[:, 1], 0.0, 1.0)
    p_cal_unharm = apply_calibrator(comp["calibrator"], p_raw_all)
    cal_method = str(engine.manifest.get("calibration_method", "first_stay_oof_platt"))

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

        observed_facts = [
            f"Primary diagnosis (recorded): {feat_row['primary_dx_norm']} ({feat_row['primary_dx_chapter']})",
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

        actionable_summary = format_actionable_driver_summary(feat_row, pos_contribs)
        clinical_risk_cat = classify_clinical_risk_category(feat_row, raw_row, final_prob_i)

        harm_note = None
        if abs(harm_delta) > 1e-6:
            harm_note = (
                f"Calibrated individual probability ({cal_unharm_i:.4f}) was averaged with a HIGH-confidence "
                f"duplicate registration ({feat_row['entity_patient_id']}) to yield {final_prob_i:.4f} (delta {harm_delta:+.4f})."
            )

        explanations = {
            "observed_patient_facts": observed_facts,
            "actionable_call_list_summary": actionable_summary,
            "clinical_risk_category": clinical_risk_cat,
            "ai_clinical_notes": build_ai_clinical_notes(
                calibrated_risk_score=final_prob_i,
                raw_risk_score=float(p_raw_all[i]),
                model_version=engine.version,
                calibration_method=cal_method,
                pos_contribs=pos_contribs,
                neg_contribs=neg_contribs,
                observed_facts=observed_facts,
                clinical_risk_category=clinical_risk_cat,
            ),
            "model_associated_risk_contributors": {
                "space_note": (
                    f"TreeSHAP values are in raw uncalibrated CatBoost log-odds space; "
                    f"final risk_score applies {cal_method} calibration."
                ),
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
                "department": str(raw_row["department"]),
                "admission_type": str(raw_row.get("admission_type", "")),
                "procedures": None if pd.isna(raw_row.get("procedures")) else str(raw_row.get("procedures")),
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
                "clinical_risk_category": clinical_risk_cat,
                "standalone_single_inference_limitation": "Single-encounter API calls lack batch duplicate context.",
            },
            model_predictions={
                "model_version": engine.version,
                "calibration_method": cal_method,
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
