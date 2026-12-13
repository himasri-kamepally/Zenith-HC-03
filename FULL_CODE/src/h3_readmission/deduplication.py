"""Conservative duplicate patient & same-stay registration detection for H3."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from h3_readmission.preprocessing import LAB_COLS


@dataclass(frozen=True)
class DuplicateCandidate:
    encounter_id_1: str
    encounter_id_2: str
    patient_id_1: str
    patient_id_2: str
    confidence: str  # "HIGH" or "MEDIUM"
    n_matching_labs: int
    age_diff: int
    evidence: str


def detect_same_stay_duplicates(
    df_clean: pd.DataFrame,
    lab_tol: float = 0.15,
) -> tuple[pd.DataFrame, list[DuplicateCandidate]]:
    """Detect suspected same-stay duplicate registrations across distinct patient_ids.

    Requires exact match on (admit_date, discharge_date, sex, department, primary_dx_norm)
    plus zero conflicting lab values, and strong corroborating evidence.
    """
    required = {"encounter_id", "patient_id", "admit_date", "discharge_date", "sex", "department", "primary_dx_norm", "age"}
    missing = required - set(df_clean.columns)
    if missing:
        raise ValueError(f"Missing required columns for duplicate detection: {sorted(missing)}")

    candidates: list[DuplicateCandidate] = []
    block_cols = ["admit_date", "discharge_date", "sex", "department", "primary_dx_norm"]

    for _, grp in df_clean.groupby(block_cols, sort=False):
        if len(grp) < 2 or grp["patient_id"].nunique() < 2:
            continue
        rows = grp.to_dict("records")
        for i in range(len(rows)):
            for j in range(i + 1, len(rows)):
                r1, r2 = rows[i], rows[j]
                if r1["patient_id"] == r2["patient_id"]:
                    continue
                age_diff = abs(int(r1["age"]) - int(r2["age"]))
                if age_diff > 5:
                    continue

                n_match = 0
                n_conflict = 0
                matched_names = []
                for col in LAB_COLS:
                    v1, v2 = r1.get(col), r2.get(col)
                    if pd.notna(v1) and pd.notna(v2):
                        tol = lab_tol if col != "sodium_mmol_l" else 1.5
                        if abs(float(v1) - float(v2)) <= tol:
                            n_match += 1
                            matched_names.append(col)
                        else:
                            n_conflict += 1

                if n_conflict > 0:
                    continue

                same_meds = r1.get("n_discharge_medications") == r2.get("n_discharge_medications")
                same_disp = r1.get("discharge_disposition") == r2.get("discharge_disposition")
                same_adm = r1.get("admission_type") == r2.get("admission_type")

                if n_match >= 2 or (n_match >= 1 and same_meds and same_disp):
                    conf = "HIGH"
                    ev = f"Exact stay+dx+sex+dept, age_diff={age_diff}, matching_labs={matched_names}"
                elif age_diff <= 2 and same_meds and same_disp and same_adm:
                    conf = "MEDIUM"
                    ev = f"Exact stay+dx+sex+dept+adm+meds+disp, age_diff={age_diff}, 0 lab conflicts"
                else:
                    continue

                candidates.append(
                    DuplicateCandidate(
                        encounter_id_1=str(r1["encounter_id"]),
                        encounter_id_2=str(r2["encounter_id"]),
                        patient_id_1=str(r1["patient_id"]),
                        patient_id_2=str(r2["patient_id"]),
                        confidence=conf,
                        n_matching_labs=n_match,
                        age_diff=age_diff,
                        evidence=ev,
                    )
                )

    # Build canonical entity_patient_id using Union-Find over HIGH + MEDIUM candidates
    parent: dict[str, str] = {pid: pid for pid in df_clean["patient_id"].unique()}

    def find(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            # Deterministic canonical representative: lexicographically smallest patient_id
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    # Only merge HIGH-confidence duplicates into canonical entity_patient_id to prevent false-positive transitive merges;
    # MEDIUM-confidence pairs are retained in candidates and flagged for audit only.
    for c in candidates:
        if c.confidence == "HIGH":
            union(c.patient_id_1, c.patient_id_2)

    out = df_clean.copy()
    out["entity_patient_id"] = out["patient_id"].map(find)

    # Also tag encounters involved in duplicate pairs
    dup_conf_map: dict[str, str] = {}
    for c in candidates:
        for eid in (c.encounter_id_1, c.encounter_id_2):
            prev = dup_conf_map.get(eid)
            if prev != "HIGH":
                dup_conf_map[eid] = c.confidence
    out["suspected_duplicate_confidence"] = out["encounter_id"].map(dup_conf_map).astype(object).fillna("NONE")
    return out, candidates
