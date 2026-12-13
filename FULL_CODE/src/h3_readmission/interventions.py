"""Evidence-backed, deterministic, clinician-reviewed intervention recommendation engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import pandas as pd

RULE_SET_VERSION = "1.0.0"

INTERVENTION_CATEGORIES = (
    "Clinician escalation",
    "Pharmacist medication reconciliation",
    "Follow-up appointment coordination",
    "Nurse outreach",
    "Discharge instruction clarification",
    "Home visit eligibility assessment",
)


@dataclass(frozen=True)
class InterventionRecommendation:
    rule_id: str
    rule_version: str
    category: str
    is_primary: bool
    triggering_facts: list[str]
    reason: str
    responsible_role: str
    requires_human_review: bool
    missing_info: list[str]
    limitations: str
    evidence_source: str = "Literature-informed (Project RED / Coleman CTI); requires independent clinician validation"
    deferred_reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def recommend_interventions(
    feat_row: pd.Series,
    calibrated_risk: float,
    pharmacist_available: bool = True,
    allow_home_visit_assessment: bool = False,
) -> list[InterventionRecommendation]:
    """Generate deterministic, auditable, clinician-reviewed care coordination suggestions.

    Grounded in transitional care evidence (Project RED / Coleman Care Transitions Intervention):
    structured post-discharge phone follow-up, medication reconciliation for polypharmacy,
    and timely outpatient appointment verification. Never diagnoses or prescribes.
    """
    recs: list[InterventionRecommendation] = []
    missing_info: list[str] = []
    if str(feat_row.get("followup_scheduled_clean", "")) == "UNKNOWN":
        missing_info.append("followup_scheduled not recorded")
    if int(feat_row.get("creatinine_ambiguous_flag", 0)) == 1:
        missing_info.append("creatinine value in ambiguous range (20-35)")
    for lab in ("hb_g_dl", "creatinine_mg_dl", "albumin_g_dl"):
        if int(feat_row.get(f"{lab}_is_missing", 0)) == 1:
            missing_info.append(f"{lab} missing")

    meds = int(feat_row.get("n_discharge_medications", 0))
    prior_6m = int(feat_row.get("prior_admissions_6m", 0))
    is_lama = int(feat_row.get("is_lama_dama", 0)) == 1
    fu_status = str(feat_row.get("followup_scheduled_clean", "UNKNOWN"))
    age = int(feat_row.get("age", 0))
    comorb_cnt = int(feat_row.get("comorbidity_count_major", 0))
    has_renal_or_hf = int(feat_row.get("comorb_heart_failure", 0)) == 1 or int(feat_row.get("comorb_ckd", 0)) == 1

    # RULE-INT-001: LAMA / DAMA discharge -> Clinician escalation & urgent nurse outreach
    if is_lama:
        recs.append(InterventionRecommendation(
            rule_id="RULE-INT-001",
            rule_version=RULE_SET_VERSION,
            category="Clinician escalation",
            is_primary=False,
            triggering_facts=["Discharge disposition: LAMA / DAMA (left against medical advice)"],
            reason="Patients leaving against medical advice have substantially elevated early unplanned return risk (34.6% in training data) and may have incomplete discharge plans.",
            responsible_role="nurse",
            requires_human_review=True,
            missing_info=missing_info,
            limitations="Requires clinician verification of discharge safety and patient willingness to re-engage.",
        ))

    # RULE-INT-002: Polypharmacy (>= 8 meds) -> Pharmacist medication reconciliation
    if meds >= 8:
        def_reason = None if pharmacist_available else "Pharmacist unavailable — deferred pending pharmacist review"
        lim = (
            "Pharmacist unavailable; medication reconciliation deferred for pharmacist review rather than reassigned to nurse."
            if not pharmacist_available
            else "Requires pharmacist/clinician review; does not authorize prescription changes."
        )
        recs.append(InterventionRecommendation(
            rule_id="RULE-INT-002",
            rule_version=RULE_SET_VERSION,
            category="Pharmacist medication reconciliation",
            is_primary=False,
            triggering_facts=[f"{meds} discharge medications prescribed (>= 8 threshold)"],
            reason="High medication burden increases risk of adherence errors, drug interactions, and adverse drug events post-discharge.",
            responsible_role="pharmacist",
            requires_human_review=True,
            missing_info=missing_info,
            limitations=lim,
            deferred_reason=def_reason,
        ))

    # RULE-INT-003: Documented absence of follow-up -> Follow-up appointment coordination
    if fu_status == "N":
        recs.append(InterventionRecommendation(
            rule_id="RULE-INT-003",
            rule_version=RULE_SET_VERSION,
            category="Follow-up appointment coordination",
            is_primary=False,
            triggering_facts=["Follow-up appointment status: N (not scheduled at discharge)"],
            reason="Documented absence of a scheduled outpatient follow-up is associated with higher unplanned return risk.",
            responsible_role="nurse",
            requires_human_review=True,
            missing_info=missing_info,
            limitations="Clinic slot availability is not observed in this dataset.",
        ))

    # RULE-INT-004: Missing follow-up status -> Verification & discharge instruction clarification
    if fu_status == "UNKNOWN":
        recs.append(InterventionRecommendation(
            rule_id="RULE-INT-004",
            rule_version=RULE_SET_VERSION,
            category="Discharge instruction clarification",
            is_primary=False,
            triggering_facts=["Follow-up appointment status is blank/unrecorded"],
            reason="Missing follow-up documentation should be verified with the patient/family rather than assuming an appointment exists.",
            responsible_role="nurse",
            requires_human_review=True,
            missing_info=missing_info,
            limitations="Appointment may have been booked outside the discharge summary.",
        ))

    # RULE-INT-005: Recurrent admissions (>= 2 in 6m) or HF/CKD complexity -> Nurse outreach (continuity review)
    if prior_6m >= 2 or (has_renal_or_hf and calibrated_risk >= 0.15):
        facts = []
        if prior_6m >= 2:
            facts.append(f"{prior_6m} prior admissions in past 6 months")
        if has_renal_or_hf:
            facts.append("Chronic heart failure or chronic kidney disease recorded")
        recs.append(InterventionRecommendation(
            rule_id="RULE-INT-005",
            rule_version=RULE_SET_VERSION,
            category="Nurse outreach",
            is_primary=False,
            triggering_facts=facts,
            reason="Frequent recent hospitalizations or high-risk cardiopulmonary/renal comorbidity warrants structured transitional care outreach.",
            responsible_role="nurse",
            requires_human_review=True,
            missing_info=missing_info,
            limitations="Socioeconomic barriers and home distance are unobserved.",
        ))

    # RULE-INT-006: Optional home visit eligibility assessment (only if explicitly enabled/configured)
    if allow_home_visit_assessment and age >= 75 and (comorb_cnt >= 2 or meds >= 8):
        recs.append(InterventionRecommendation(
            rule_id="RULE-INT-006",
            rule_version=RULE_SET_VERSION,
            category="Home visit eligibility assessment",
            is_primary=False,
            triggering_facts=[f"Age {age} (>= 75) with {comorb_cnt} major comorbidities and {meds} medications"],
            reason="Older adults with multimorbidity/polypharmacy may benefit from home-visit eligibility screening if local outreach capacity exists.",
            responsible_role="nurse",
            requires_human_review=True,
            missing_info=missing_info,
            limitations="Home visit services are not guaranteed available unless explicitly configured by hospital.",
        ))

    # RULE-INT-007: Default baseline nurse outreach if selected on call list without above triggers
    if not recs:
        recs.append(InterventionRecommendation(
            rule_id="RULE-INT-007",
            rule_version=RULE_SET_VERSION,
            category="Nurse outreach",
            is_primary=False,
            triggering_facts=[f"Calibrated 30-day unplanned risk: {calibrated_risk:.1%}"],
            reason="Selected within weekly care-coordination capacity for standard post-discharge symptom and adherence check-in.",
            responsible_role="nurse",
            requires_human_review=True,
            missing_info=missing_info,
            limitations="No specific single-rule trigger; clinician determines outreach focus.",
        ))

    # Promote highest-priority recommendation to primary
    priority_order = {
        "Clinician escalation": 0,
        "Pharmacist medication reconciliation": 1,
        "Follow-up appointment coordination": 2,
        "Nurse outreach": 3,
        "Discharge instruction clarification": 4,
        "Home visit eligibility assessment": 5,
    }
    recs.sort(key=lambda r: priority_order.get(r.category, 99))
    primary = recs[0]
    recs[0] = InterventionRecommendation(
        rule_id=primary.rule_id,
        rule_version=primary.rule_version,
        category=primary.category,
        is_primary=True,
        triggering_facts=primary.triggering_facts,
        reason=primary.reason,
        responsible_role=primary.responsible_role,
        requires_human_review=primary.requires_human_review,
        missing_info=primary.missing_info,
        limitations=primary.limitations,
        evidence_source=primary.evidence_source,
        deferred_reason=primary.deferred_reason,
    )
    return recs
