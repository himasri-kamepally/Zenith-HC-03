"""Scenario-based Impact Estimation, Official vs Operational Fairness Audit, and Allocation Policy Comparisons."""

from __future__ import annotations

import json
from typing import Any

import numpy as np
import pandas as pd

from h3_readmission.cds_config import load_cds_config
from h3_readmission.config import ProjectPaths, get_paths
from h3_readmission.deduplication import detect_same_stay_duplicates
from h3_readmission.engine import ProductionReadmissionEngine
from h3_readmission.features import engineer_features, get_feature_columns
from h3_readmission.modeling import _get_official_evaluate
from h3_readmission.patient_intelligence import build_patient_intelligence_batch
from h3_readmission.phase2_calibration import _build_fullsize_26w_split, apply_calibrator
from h3_readmission.phase2_finalize import _fit_cb_custom, _fit_first_stay_oof_platt
from h3_readmission.preprocessing import preprocess_dataframe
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


def _evaluate_allocation_policies(
    eval_df: pd.DataFrame,
    official_evaluate,
) -> dict[str, Any]:
    """Compare unconstrained top-50 against alternative fairness-oriented weekly allocation policies out-of-sample."""
    df = eval_df.copy().reset_index(drop=True)
    y = df["unplanned_30d"].to_numpy().astype(int)
    total_pos = int(y.sum())

    sel_unconstrained = official_evaluate.weekly_selection(df).to_numpy()

    def _select_with_u40_floor(k_u40: int, clinical_u40_filter: bool = False) -> np.ndarray:
        sel = np.zeros(len(df), dtype=float)
        for _, g in df.groupby("discharge_week_start", sort=True):
            pool_u40 = g[g["age_band"] == "<40"]
            if clinical_u40_filter:
                eligible = pool_u40[
                    (pool_u40["department"] != "Obstetrics & Gynaecology")
                    | (pool_u40["prior_admissions_6m"] >= 1)
                    | (pool_u40["discharge_disposition"].astype(str).str.startswith("LAMA"))
                ]
                if len(eligible) >= k_u40:
                    pool_u40 = eligible
            idx_u40 = pool_u40.sort_values(["risk_score", "encounter_id"], ascending=[False, True]).head(k_u40).index
            sel[idx_u40] = 1.0
            rem = g[~g.index.isin(idx_u40)].sort_values(["risk_score", "encounter_id"], ascending=[False, True]).head(50 - len(idx_u40)).index
            sel[rem] = 1.0
        return sel

    def _select_proportional_age_quotas() -> np.ndarray:
        sel = np.zeros(len(df), dtype=float)
        for _, g in df.groupby("discharge_week_start", sort=True):
            n_g = len(g)
            if n_g <= 50:
                sel[g.index] = 1.0
                continue
            counts = g["age_band"].value_counts()
            quotas = {b: int(round(50.0 * counts.get(b, 0) / n_g)) for b in ["<40", "40-59", "60-74", "75+"]}
            # Adjust rounding delta on largest band
            diff = 50 - sum(quotas.values())
            if diff != 0:
                max_b = max(quotas, key=lambda b: quotas[b])
                quotas[max_b] = max(0, quotas[max_b] + diff)
            chosen_idx = []
            for b, q in quotas.items():
                sub_b = g[g["age_band"] == b].sort_values(["risk_score", "encounter_id"], ascending=[False, True]).head(q).index
                chosen_idx.extend(sub_b.tolist())
            sel[chosen_idx] = 1.0
            if len(chosen_idx) < 50:
                rem = g[~g.index.isin(chosen_idx)].sort_values(["risk_score", "encounter_id"], ascending=[False, True]).head(50 - len(chosen_idx)).index
                sel[rem] = 1.0
        return sel

    policies = {
        "unconstrained_top50": sel_unconstrained,
        "floor5_u40": _select_with_u40_floor(5, clinical_u40_filter=False),
        "floor8_u40": _select_with_u40_floor(8, clinical_u40_filter=False),
        "floor5_u40_non_routine_clinical": _select_with_u40_floor(5, clinical_u40_filter=True),
        "proportional_age_quotas": _select_proportional_age_quotas(),
    }

    overall_summary: dict[str, Any] = {}
    age_band_table: dict[str, Any] = {b: {} for b in ["<40", "40-59", "60-74", "75+"]}
    base_hits = float((sel_unconstrained * y).sum())

    for pname, sel in policies.items():
        # Weekly mean recall@50
        weekly_recs = []
        for _, g in df.groupby("discharge_week_start", sort=True):
            pos = int(g["unplanned_30d"].sum())
            if pos > 0:
                weekly_recs.append(float((sel[g.index] * g["unplanned_30d"].to_numpy()).sum() / pos))
        hits_tot = float((sel * y).sum())
        m_u40 = (df["age_band"] == "<40").to_numpy()
        u40_pos = int(y[m_u40].sum())
        u40_rec = float((sel[m_u40] * y[m_u40]).sum() / u40_pos) if u40_pos else 0.0
        u40_share = float(sel[m_u40].sum() / sel.sum()) if sel.sum() > 0 else 0.0

        overall_summary[pname] = {
            "overall_recall50_weekly_mean": round(float(np.mean(weekly_recs)), 4),
            "overall_recall50_pooled": round(hits_tot / total_pos, 4) if total_pos else 0.0,
            "total_unplanned_readmissions_reached": round(hits_tot, 1),
            "net_change_vs_unconstrained": round(hits_tot - base_hits, 1),
            "u40_recall50": round(u40_rec, 4),
            "u40_call_share": round(u40_share, 4),
        }

        for band in ["<40", "40-59", "60-74", "75+"]:
            mb = (df["age_band"] == band).to_numpy()
            npos = int(y[mb].sum())
            age_band_table[band][pname] = {
                "n": int(mb.sum()),
                "n_unplanned": npos,
                "recall50": round(float((sel[mb] * y[mb]).sum() / npos), 4) if npos else 0.0,
                "call_share": round(float(sel[mb].sum() / sel.sum()), 4) if sel.sum() > 0 else 0.0,
            }

    # Preserve legacy per-band concise keys for existing frontend compatibility while adding full mitigation comparison
    legacy_comp = {}
    for band in ["<40", "40-59", "60-74", "75+"]:
        b_pol = age_band_table[band]
        legacy_comp[band] = {
            "n": b_pol["unconstrained_top50"]["n"],
            "n_unplanned": b_pol["unconstrained_top50"]["n_unplanned"],
            "official_recall50": b_pol["unconstrained_top50"]["recall50"],
            "floor5_u40_recall50": b_pol["floor5_u40"]["recall50"],
            "floor8_u40_recall50": b_pol["floor8_u40"]["recall50"],
            "proportional_recall50": b_pol["proportional_age_quotas"]["recall50"],
            "official_share": b_pol["unconstrained_top50"]["call_share"],
            "floor5_u40_share": b_pol["floor5_u40"]["call_share"],
            "floor8_u40_share": b_pol["floor8_u40"]["call_share"],
            "proportional_share": b_pol["proportional_age_quotas"]["call_share"],
        }

    return {
        "policy_summary": overall_summary,
        "by_age_band": legacy_comp,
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

    sample_week = weeks[-1]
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

    from h3_readmission.call_list import export_monday_morning_call_list
    assert sample_call_list is not None
    export_monday_morning_call_list(
        sample_call_list,
        out_csv=paths.reports_dir / f"monday_morning_call_list_{sample_week}.csv",
        out_pdf=paths.reports_dir / f"monday_morning_call_list_{sample_week}.pdf",
        hospital_name=cfg["hospital_name"],
    )

    # 2. Impact Estimation Scenarios across all 26 test weeks with new calibrated predictions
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

    mod = cfg["impact_scenarios"]["moderate"]
    for k_cap in (25, 50, 75):
        risks_k = []
        for wk in weeks:
            op_k = build_operational_weekly_call_list(records, wk, capacity=k_cap, cfg=cfg)
            risks_k.extend([s["calibrated_risk_score"] for s in op_k["selected"]])
        r_k = estimate_scenario_impact(np.array(risks_k), mod["contact_success_prob"], mod["relative_risk_reduction"], f"moderate_K{k_cap}_26_weeks")
        r_k["weekly_avg_averted"] = round(r_k["estimated_readmissions_averted"] / len(weeks), 3)
        impact_scenarios.append(r_k)

    # 3. Surprise Challenge Simulations on sample_week (K=35, Pharmacist unavailable, Nurse tight cap)
    cfg_no_pharm = json.loads(json.dumps(cfg))
    cfg_no_pharm["staff"]["roles"]["pharmacist"]["available"] = False
    cfg_tight_nurse = json.loads(json.dumps(cfg))
    cfg_tight_nurse["staff"]["roles"]["nurse"]["max_weekly_patients"] = 12
    sim_cap35 = build_operational_weekly_call_list(records, sample_week, capacity=35, cfg=cfg)
    sim_nopharm = build_operational_weekly_call_list(records, sample_week, capacity=50, cfg=cfg_no_pharm)
    sim_tight_nurse = build_operational_weekly_call_list(records, sample_week, capacity=50, cfg=cfg_tight_nurse)

    surprise_sims = {
        "baseline_K50_pharm_avail": sample_call_list["staff_workload"],
        "surprise_K35": sim_cap35["staff_workload"],
        "surprise_pharmacist_unavailable": sim_nopharm["staff_workload"],
        "surprise_tight_nurse_cap_12_each": sim_tight_nurse["staff_workload"],
    }

    # 4. Out-of-Sample Fairness Audit & Allocation Policy Comparison on Patient-Disjoint 26w First-Stay Cohort (n=5,474)
    raw_train = pd.read_csv(paths.train_csv, dtype={"encounter_id": str, "patient_id": str})
    labels = pd.read_csv(paths.train_labels_csv, dtype={"encounter_id": str})
    clean_train, _ = preprocess_dataframe(raw_train)
    dedup_train, _ = detect_same_stay_duplicates(clean_train)
    feat_train = engineer_features(dedup_train)
    full_cols = get_feature_columns()

    fit_26w, val_26w_first = _build_fullsize_26w_split(feat_train, selection_mode="first_stay", seed=42)
    cb_oos = _fit_cb_custom(fit_26w, full_cols, seed=42)
    cal_oos, _, _ = _fit_first_stay_oof_platt(fit_26w, full_cols, seed=42)
    p_oos = apply_calibrator(cal_oos, np.clip(cb_oos.predict_proba(val_26w_first)[:, 1], 0.0, 1.0))

    eval_oos_df = val_26w_first[["encounter_id", "department", "prior_admissions_6m", "discharge_disposition"]].copy()
    eval_oos_df["risk_score"] = p_oos
    eval_oos_df = eval_oos_df.merge(labels, on="encounter_id")
    policy_analysis = _evaluate_allocation_policies(eval_oos_df, official_evaluate)

    # Save 3 concrete dataset-derived patient explanation examples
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
        "fairness_policy_comparison_oos": policy_analysis,
        "fairness_policy_comparison_holdout": policy_analysis["by_age_band"],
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
    print("\n=== FAIRNESS POLICY COMPARISON (OOS FIRST-STAY 26W) ===")
    print(pd.DataFrame(res["fairness_policy_comparison_oos"]["policy_summary"]).T.to_string())
    print("\n=== BY AGE BAND ===")
    print(pd.DataFrame(res["fairness_policy_comparison_holdout"]).T.to_string())
