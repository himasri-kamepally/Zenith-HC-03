"""Weekly prioritization (Official vs Operational modes) and staff assignment engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
import pandas as pd

from h3_readmission.patient_intelligence import PatientIntelligenceRecord


@dataclass
class OperationalCallEntry:
    rank: int
    entity_patient_id: str
    primary_encounter_id: str
    source_encounter_ids: list[str]
    patient_ids: list[str]
    discharge_date: str
    discharge_week_start: str
    calibrated_risk_score: float
    duplicate_confidence: str
    requires_clinician_escalation: bool
    primary_intervention: str
    secondary_interventions: list[str]
    assigned_role: str
    assigned_staff_slot: str
    review_status: str
    concise_risk_factors: str
    override_note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def select_official_top_k_encounters(
    week_df: pd.DataFrame,
    k: int = 50,
) -> pd.DataFrame:
    """Official evaluation mode: rank encounters by calibrated risk_score (descending), top-K."""
    if len(week_df) == 0 or k <= 0:
        return week_df.iloc[0:0].copy()
    ordered = week_df.sort_values(
        by=["risk_score", "encounter_id"],
        ascending=[False, True],
        kind="mergesort",
    )
    return ordered.head(min(k, len(ordered))).copy()


def build_operational_weekly_call_list(
    records: list[PatientIntelligenceRecord],
    discharge_week_start: str,
    capacity: int = 50,
    waitlist_size: int = 15,
    cfg: dict[str, Any] | None = None,
    forced_entity_ids: dict[str, str] | None = None,
    excluded_entity_ids: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Operational care-coordination mode: select up to `capacity` unique patient entities for a week.

    - Deduplicates HIGH-confidence duplicate registrations into one outreach slot while preserving all
      source encounter_ids.
    - Keeps MEDIUM-confidence uncertain matches separate and flagged for human identity review.
    - Supports clinician overrides (forced / excluded entities with documented reasons).
    - Assigns staff roles based on configurable nurse/pharmacist availability.
    """
    week_recs = [r for r in records if r.discharge_week_start == discharge_week_start]
    if not week_recs:
        return {
            "discharge_week_start": discharge_week_start,
            "capacity": capacity,
            "n_week_encounters": 0,
            "n_unique_entities": 0,
            "selected": [],
            "waitlist": [],
            "staff_workload": {"unique_patients_contacted": 0, "total_tasks": 0, "by_role": {}},
        }

    # Group HIGH-confidence duplicates by entity_patient_id; keep MEDIUM/NONE as distinct entity_patient_id
    by_entity: dict[str, list[PatientIntelligenceRecord]] = {}
    for r in week_recs:
        ent = r.inferred_attributes["entity_patient_id"]
        by_entity.setdefault(ent, []).append(r)

    forced = forced_entity_ids or {}
    excluded = excluded_entity_ids or {}

    candidates: list[dict[str, Any]] = []
    for ent, grp in by_entity.items():
        if ent in excluded:
            continue
        # Deterministic representative encounter: highest calibrated_risk_score, then encounter_id
        grp_sorted = sorted(grp, key=lambda x: (-x.model_predictions["calibrated_risk_score"], x.encounter_id))
        rep = grp_sorted[0]
        is_forced = ent in forced
        candidates.append({
            "entity_patient_id": ent,
            "rep": rep,
            "all_encounters": [g.encounter_id for g in grp_sorted],
            "all_patients": sorted({g.patient_id for g in grp_sorted}),
            "risk": float(rep.model_predictions["calibrated_risk_score"]),
            "esc": bool(rep.safety["requires_clinician_escalation"]),
            "is_forced": is_forced,
            "override_note": forced.get(ent),
        })

    # Deterministic sort: forced overrides first, then calibrated risk descending, escalation flag, entity_id
    candidates.sort(key=lambda c: (not c["is_forced"], -c["risk"], not c["esc"], c["entity_patient_id"]))

    staff_cfg = (cfg or {}).get("staff", {}).get("roles", {})
    n_nurses = max(1, int(staff_cfg.get("nurse", {}).get("count", 2)))
    pharm_avail = bool(staff_cfg.get("pharmacist", {}).get("available", True))
    n_pharms = max(1, int(staff_cfg.get("pharmacist", {}).get("count", 1))) if pharm_avail else 0

    nurse_rr = 0
    pharm_rr = 0

    def _assign_entry(item: dict[str, Any], rank: int) -> OperationalCallEntry:
        nonlocal nurse_rr, pharm_rr
        rep: PatientIntelligenceRecord = item["rep"]
        recs = rep.interventions
        prim = recs[0]
        secs = [x["category"] for x in recs[1:]]
        role = prim["responsible_role"]
        if role == "pharmacist":
            if pharm_avail and n_pharms > 0:
                slot = f"Pharmacist-{(pharm_rr % n_pharms) + 1}"
                pharm_rr += 1
            else:
                slot = "DEFERRED-PHARMACIST"
        else:
            slot = f"Nurse-{(nurse_rr % n_nurses) + 1}"
            nurse_rr += 1

        # Concise actionable risk factors (top 2 observed facts/drivers)
        pos = rep.explanations["model_associated_risk_contributors"]["risk_increasing"]
        top_txt = "; ".join(p["readable"] for p in pos[:2]) if pos else rep.explanations["observed_patient_facts"][0]

        return OperationalCallEntry(
            rank=rank,
            entity_patient_id=item["entity_patient_id"],
            primary_encounter_id=rep.encounter_id,
            source_encounter_ids=item["all_encounters"],
            patient_ids=item["all_patients"],
            discharge_date=rep.discharge_date,
            discharge_week_start=rep.discharge_week_start,
            calibrated_risk_score=round(item["risk"], 4),
            duplicate_confidence=rep.inferred_attributes["duplicate_confidence"],
            requires_clinician_escalation=item["esc"],
            primary_intervention=prim["category"],
            secondary_interventions=secs,
            assigned_role=role,
            assigned_staff_slot=slot,
            review_status="Pending clinician review",
            concise_risk_factors=top_txt[:110],
            override_note=item["override_note"],
        )

    selected_items = candidates[:max(0, capacity)]
    waitlist_items = candidates[max(0, capacity): max(0, capacity) + max(0, waitlist_size)]

    selected = [_assign_entry(it, idx + 1) for idx, it in enumerate(selected_items)]
    waitlist = [_assign_entry(it, idx + 1 + len(selected)) for idx, it in enumerate(waitlist_items)]

    # Workload summary: distinguish unique patients contacted vs total tasks (primary + secondary)
    role_counts: dict[str, int] = {}
    slot_counts: dict[str, int] = {}
    total_tasks = 0
    for s in selected:
        role_counts[s.assigned_role] = role_counts.get(s.assigned_role, 0) + 1
        slot_counts[s.assigned_staff_slot] = slot_counts.get(s.assigned_staff_slot, 0) + 1
        total_tasks += 1 + len(s.secondary_interventions)

    return {
        "discharge_week_start": discharge_week_start,
        "capacity": capacity,
        "n_week_encounters": len(week_recs),
        "n_unique_entities": len(by_entity),
        "n_high_conf_duplicates_collapsed": len(week_recs) - len(by_entity),
        "selected": [s.to_dict() for s in selected],
        "waitlist": [w.to_dict() for w in waitlist],
        "staff_workload": {
            "selected_for_outreach": len(selected),
            "patients_contacted_simulated": 0,
            "total_tasks_including_secondary": total_tasks,
            "by_role": role_counts,
            "by_staff_slot": slot_counts,
            "pharmacist_available": pharm_avail,
        },
    }
