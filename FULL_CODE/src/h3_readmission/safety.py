"""Mandatory clinical safety, escalation, and data-quality warning layer (separate from ML risk)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd

SAFETY_LAYER_VERSION = "1.0.0"


@dataclass(frozen=True)
class SafetyAssessment:
    requires_clinician_escalation: bool
    escalation_reasons: list[str]
    data_quality_warnings: list[str]
    missing_critical_info: list[str]
    uncertain_duplicate_warning: str | None
    safety_disclaimer: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def assess_clinical_safety(
    feat_row: pd.Series,
    cfg: dict[str, Any] | None = None,
) -> SafetyAssessment:
    """Evaluate deterministic safety and data-quality flags independent of ML risk score.

    A low predicted readmission score never suppresses urgent clinical safety flags.
    """
    safety_cfg = (cfg or {}).get("safety", {})
    crit = safety_cfg.get("critical_lab_thresholds", {
        "hb_g_dl_low": 7.0,
        "potassium_mmol_l_high": 5.5,
        "potassium_mmol_l_low": 3.0,
        "sodium_mmol_l_low": 125.0,
        "creatinine_mg_dl_high": 3.0,
    })

    escalation_reasons: list[str] = []
    dq_warnings: list[str] = []
    missing_critical: list[str] = []

    # 1. Critical lab values (on cleaned measurements)
    hb = feat_row.get("hb_g_dl")
    if pd.notna(hb) and float(hb) < float(crit.get("hb_g_dl_low", 7.0)):
        escalation_reasons.append(f"Low haemoglobin at discharge ({float(hb):.1f} g/dL < 7.0)")
    k = feat_row.get("potassium_mmol_l")
    if pd.notna(k):
        if float(k) > float(crit.get("potassium_mmol_l_high", 5.5)):
            escalation_reasons.append(f"Hyperkalaemia at discharge ({float(k):.1f} mmol/L > 5.5)")
        elif float(k) < float(crit.get("potassium_mmol_l_low", 3.0)):
            escalation_reasons.append(f"Hypokalaemia at discharge ({float(k):.1f} mmol/L < 3.0)")
    na = feat_row.get("sodium_mmol_l")
    if pd.notna(na) and float(na) < float(crit.get("sodium_mmol_l_low", 125.0)):
        escalation_reasons.append(f"Marked hyponatraemia at discharge ({float(na):.1f} mmol/L < 125)")
    cr = feat_row.get("creatinine_mg_dl")
    if pd.notna(cr) and float(cr) > float(crit.get("creatinine_mg_dl_high", 3.0)):
        escalation_reasons.append(f"Markedly elevated creatinine ({float(cr):.2f} mg/dL > 3.0)")

    if int(feat_row.get("is_lama_dama", 0)) == 1:
        escalation_reasons.append("Left against medical advice (LAMA / DAMA)")

    # 2. Data quality & OOD warnings
    for lab in ("hb", "creatinine", "sodium", "potassium", "hba1c", "wbc"):
        if int(feat_row.get(f"{lab}_unit_error_flag", 0)) == 1:
            dq_warnings.append(f"{lab} unit error auto-normalized")
    if int(feat_row.get("creatinine_ambiguous_flag", 0)) == 1:
        dq_warnings.append("creatinine in ambiguous range (20-35); treated as missing pending clinician verification")
    if str(feat_row.get("primary_dx_quality_flag", "standard")).startswith("unmapped"):
        dq_warnings.append("unseen or unmapped diagnosis code")

    # 3. Missing critical information
    if str(feat_row.get("followup_scheduled_clean", "")) == "UNKNOWN":
        missing_critical.append("followup_scheduled not recorded")
    for col in ("hb_g_dl", "creatinine_mg_dl", "sodium_mmol_l", "potassium_mmol_l"):
        if int(feat_row.get(f"{col}_is_missing", 0)) == 1:
            missing_critical.append(f"{col} not ordered/missing")

    # 4. Uncertain duplicate identity warning (MEDIUM confidence kept visible for human review)
    dup_conf = str(feat_row.get("suspected_duplicate_confidence", "NONE"))
    uncertain_dup = None
    if dup_conf == "MEDIUM":
        uncertain_dup = "MEDIUM-confidence suspected duplicate stay; NOT auto-merged — verify patient identity before outreach."

    disclaimer = safety_cfg.get(
        "disclaimer",
        "CLINICAL DECISION SUPPORT ONLY: Risk scores and suggested interventions assist clinicians and do not replace medical judgment, emergency triage, or prescribing authority.",
    )
    return SafetyAssessment(
        requires_clinician_escalation=len(escalation_reasons) > 0,
        escalation_reasons=escalation_reasons,
        data_quality_warnings=dq_warnings,
        missing_critical_info=missing_critical,
        uncertain_duplicate_warning=uncertain_dup,
        safety_disclaimer=disclaimer,
    )
