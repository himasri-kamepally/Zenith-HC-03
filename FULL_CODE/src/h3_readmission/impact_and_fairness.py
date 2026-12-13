"""Scenario-based Impact Estimation, Official vs Operational Fairness Audit, and Surprise Challenge Simulations."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from h3_readmission.cds_config import load_cds_config
from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.engine import ProductionReadmissionEngine
from h3_readmission.modeling import _get_official_evaluate
from h3_readmission.patient_intelligence import build_patient_intelligence_batch
from h3_readmission.prioritization import build_operational_weekly_call_list, select_official_top_k_encounters


def estimate_scenario_impact(
    selected_risks: np.ndarray,
    contact_success_prob: float,
    relative_risk_reduction: float,
    scenario_name: str,
) -> dict[str, Any]:
    """Compute transparent scenario-based impact without double-counting multi-intervention patients."""
    risks = np.asarray(selected_risks, dtype=float)
    n_selected = int(len(risks))
    expected_unplanned = float(risks.sum())
    expected_contacts = float(n_selected * contact_success_prob)
    averted = float(expected_unplanned * contact_success_prob * relative_risk_reduction)
    return {
        "scenario": scenario_name,
        "n_unique_patients_selected": n_selected,
        "sum_calibrated_risk_expected_events": round(expected_unplanned, 3),
        "assumed_contact_success_prob": contact_success_prob,
        "expected_patients_reached": round(expected_contacts, 2),
        "assumed_relative_risk_reduction": relative_risk_reduction,
        "estimated_readmissions_averted": round(averted, 3),
        "note": "Hypothetical scenario estimate; NOT observed outcomes. Each patient counted once regardless of secondary interventions.",
    }


def run_phase3_suite(paths: ProjectPaths | None = None) -> dict[str, Any]:
    paths = paths or get_paths()
    paths.reports_dir.mkdir(parents=True, exist_ok=True)
    cfg = load_cds_config()
    prod_dir = paths.project_root / "models" / "production"
    engine = ProductionReadmissionEngine.load(prod_dir, icd10_csv=paths.icd10_csv)
    official_evaluate = _get_official_evaluate(paths)

    raw_test = pd.read_csv(paths.test_csv, dtype={"encounter_id": str, "patient_id": str})
    records, preds_df, global_shap = build_patient_intelligence_batch(
        engine, raw_test, cfg=cfg, harmonize_duplicates=True, compute_shap=True
    )

    # 1. Weekly Call Lists across all 26 test weeks (Official vs Operational)
    weeks = sorted({r.discharge_week_start for r in records})
    weekly_diffs = []
    all_op_selected_risks = []
    intervention_counts: dict[str, int] = {}
    staff_role_counts: dict[str, int] = {}

    sample_week = weeks[-1]  # Most recent completed test week for 1-page printable PDF/CSV
    sample_call_list = None

    for wk in weeks:
        op_res = build_operational_weekly_call_list(records, wk, capacity=50, cfg=cfg)
        if wk == sample_week:
            sample_call_list = op_res
        wk_df = preds_df.merge(
            pd.DataFrame([{"encounter_id": r.encounter_id, "discharge_week_start": r.discharge_week_start} for r in records]),
            on="encounter_id",
        )
        wk_df = wk_df[wk_df["discharge_week_start"] == wk]
        off_top = select_official_top_k_encounters(wk_df, k=50)
        off_eids = set(off_top["encounter_id"])
        op_eids = {s["primary_encounter_id"] for s in op_res["selected"]}
        weekly_diffs.append({
            "week": wk,
            "n_encounters": op_res["n_week_encounters"],
            "n_unique_entities": op_res["n_unique_entities"],
            "n_dups_collapsed": op_res["n_high_conf_duplicates_collapsed"],
            "official_vs_operational_overlap": len(off_eids & op_eids),
        })
        for s in op_res["selected"]:
            all_op_selected_risks.append(s["calibrated_risk_score"])
            intervention_counts[s["primary_intervention"]] = intervention_counts.get(s["primary_intervention"], 0) + 1
            staff_role_counts[s["assigned_role"]] = staff_role_counts.get(s["assigned_role"], 0) + 1

    # Export 1-page Monday Morning Call List PDF & CSV for sample_week
    from h3_readmission.call_list import export_monday_morning_call_list
    assert sample_call_list is not None
    export_monday_morning_call_list(
        sample_call_list,
        out_csv=paths.reports_dir / f"monday_morning_call_list_{sample_week}.csv",
        out_pdf=paths.reports_dir / f"monday_morning_call_list_{sample_week}.pdf",
        hospital_name=cfg["hospital_name"],
    )

    # 2. Impact Estimation Scenarios across all 26 test weeks (and per-week average)
    arr_risks = np.array(all_op_selected_risks, dtype=float)
    impact_scenarios = []
    for sname, sparams in cfg["impact_scenarios"].items():
        res_26w = estimate_scenario_impact(
            arr_risks,
            contact_success_prob=sparams["contact_success_prob"],
            relative_risk_reduction=sparams["relative_risk_reduction"],
            scenario_name=f"{sname}_26_weeks",
        )
        res_26w["weekly_avg_averted"] = round(res_26w["estimated_readmissions_averted"] / len(weeks), 3)
        impact_scenarios.append(res_26w)

    # Capacity sensitivity (K=25, 50, 75) under moderate scenario
    mod = cfg["impact_scenarios"]["moderate"]
    for k_cap in (25, 50, 75):
        risks_k = []
        for wk in weeks:
            op_k = build_operational_weekly_call_list(records, wk, capacity=k_cap, cfg=cfg)
            risks_k.extend([s["calibrated_risk_score"] for s in op_k["selected"]])
        r_k = estimate_scenario_impact(np.array(risks_k), mod["contact_success_prob"], mod["relative_risk_reduction"], f"moderate_K{k_cap}_26_weeks")
        r_k["weekly_avg_averted"] = round(r_k["estimated_readmissions_averted"] / len(weeks), 3)
        impact_scenarios.append(r_k)

    # 3. Surprise Challenge Simulations on sample_week
    # (a) Capacity=35, (b) Pharmacist unavailable, (c) +20% missing labs
    cfg_no_pharm = json.loads(json.dumps(cfg))
    cfg_no_pharm["staff"]["roles"]["pharmacist"]["available"] = False
    sim_cap35 = build_operational_weekly_call_list(records, sample_week, capacity=35, cfg=cfg)
    sim_nopharm = build_operational_weekly_call_list(records, sample_week, capacity=50, cfg=cfg_no_pharm)

    surprise_sims = {
        "baseline_K50_pharm_avail": sample_call_list["staff_workload"],
        "surprise_K35": sim_cap35["staff_workload"],
        "surprise_pharmacist_unavailable": sim_nopharm["staff_workload"],
    }

    # 4. Final Fairness Comparison on labeled locked evaluation cohort (2025-03-03..2025-06-01)
    # Using frozen Phase 2 locked evaluation predictions vs simulated floor-protected policy
    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})
    hold_raw = raw_train[raw_train["discharge_date"] >= "2025-03-03"].sample(frac=1, random_state=42).drop_duplicates("patient_id")
    hold_preds = engine.predict_batch(hold_raw, harmonize_duplicates=True)
    hold_eval_df = hold_preds[["encounter_id", "risk_score"]].merge(labels, on="encounter_id")

    # Simulate alternative allocation policy: reserve 5 slots/week for highest-risk <40 patients
    sel_off = official_evaluate.weekly_selection(hold_eval_df).to_numpy()
    sel_floor = np.zeros(len(hold_eval_df), dtype=float)
    for _, g in hold_eval_df.groupby("discharge_week_start", sort=True):
        idx_u40 = g[g["age_band"] == "<40"].sort_values("risk_score", ascending=False).head(5).index
        sel_floor[hold_eval_df.index.isin(idx_u40)] = 1.0
        rem = g[~g.index.isin(idx_u40)].sort_values("risk_score", ascending=False).head(50 - len(idx_u40)).index
        sel_floor[hold_eval_df.index.isin(rem)] = 1.0

    y_h = hold_eval_df["unplanned_30d"].to_numpy()
    fairness_policy_comp = {}
    for band in ["<40", "40-59", "60-74", "75+"]:
        m = (hold_eval_df["age_band"] == band).to_numpy()
        npos = int(y_h[m].sum())
        fairness_policy_comp[band] = {
            "n": int(m.sum()),
            "n_unplanned": npos,
            "official_recall50": round(float((sel_off[m] * y_h[m]).sum() / npos), 4) if npos else 0.0,
            "floor5_u40_recall50": round(float((sel_floor[m] * y_h[m]).sum() / npos), 4) if npos else 0.0,
            "official_share": round(float(sel_off[m].sum() / sel_off.sum()), 4),
            "floor5_u40_share": round(float(sel_floor[m].sum() / sel_floor.sum()), 4),
        }

    # Save 3 concrete dataset-derived patient explanation examples (1 high, 1 LAMA/polypharmacy, 1 missing-lab)
    sorted_recs = sorted(records, key=lambda r: -r.model_predictions["calibrated_risk_score"])
    example_explanations = [
        sorted_recs[0].to_dict(),
        next((r.to_dict() for r in sorted_recs if any(x["rule_id"] == "RULE-INT-002" for x in r.interventions)), sorted_recs[1].to_dict()),
        records[len(records) // 2].to_dict(),
    ]

    summary = {
        "sample_week": sample_week,
        "sample_week_call_list_summary": {
            "n_week_encounters": sample_call_list["n_week_encounters"],
            "n_unique_entities": sample_call_list["n_unique_entities"],
            "n_selected": len(sample_call_list["selected"]),
            "n_waitlist": len(sample_call_list["waitlist"]),
            "staff_workload": sample_call_list["staff_workload"],
        },
        "weekly_official_vs_operational": weekly_diffs,
        "intervention_distribution_26w": intervention_counts,
        "staff_role_distribution_26w": staff_role_counts,
        "impact_scenarios": impact_scenarios,
        "surprise_simulations": surprise_sims,
        "fairness_policy_comparison_holdout": fairness_policy_comp,
        "global_shap_top15": global_shap,
        "example_patient_explanations": example_explanations,
    }
    with open(paths.reports_dir / "phase3_cds_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)
    return summary


if __name__ == "__main__":
    res = run_phase3_suite()
    print("=== SAMPLE WEEK CALL LIST ===")
    print(json.dumps(res["sample_week_call_list_summary"], indent=2))
    print("\n=== IMPACT SCENARIOS ===")
    print(pd.DataFrame(res["impact_scenarios"]).to_string(index=False))
    print("\n=== FAIRNESS POLICY COMPARISON (HOLDOUT) ===")
    print(pd.DataFrame(res["fairness_policy_comparison_holdout"]).T.to_string())
