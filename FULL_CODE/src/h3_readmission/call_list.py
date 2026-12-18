"""One-page printable Monday Morning Call List generator (PDF + CSV)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd


def export_monday_morning_call_list(
    call_list_result: dict[str, Any],
    out_csv: Path,
    out_pdf: Path,
    hospital_name: str = "Chandrapuri District Hospital",
    generated_at: str | None = None,
) -> tuple[Path, Path]:
    """Export operational Monday morning call list to CSV and a compact 1-page printable PDF."""
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)

    ts = generated_at or datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    wk = call_list_result["discharge_week_start"]
    cap = call_list_result["capacity"]
    selected = call_list_result["selected"]

    # 1. CSV export distinguishing observed recorded facts vs non-causal statistical risk drivers
    rows = []
    for s in selected:
        rows.append({
            "rank": s["rank"],
            "call_tier": s.get("call_tier", "P2"),
            "call_required": "YES" if s.get("call_required", True) else "NO",
            "encounter_id": s["primary_encounter_id"],
            "patient_id": ",".join(s["patient_ids"]),
            "entity_patient_id": s["entity_patient_id"],
            "discharge_date": s["discharge_date"],
            "calibrated_risk_score": s["calibrated_risk_score"],
            "escalation_flag": "YES" if s["requires_clinician_escalation"] else "NO",
            "primary_intervention": s["primary_intervention"],
            "assigned_staff": s["assigned_staff_slot"],
            "review_status": s["review_status"],
            "observed_clinical_facts": s.get("observed_clinical_facts", ""),
            "model_risk_drivers_non_causal": s["concise_risk_factors"],
            "concise_risk_factors": s["concise_risk_factors"],
            "tier_reason": s.get("tier_reason", ""),
            "duplicate_confidence": s["duplicate_confidence"],
        })
    df_csv = pd.DataFrame(rows)
    df_csv.to_csv(out_csv, index=False)

    # 2. Compact 1-page printable PDF (A4 landscape)
    fig = plt.figure(figsize=(11.69, 8.27), dpi=150)
    ax = fig.add_axes([0.02, 0.055, 0.96, 0.845])
    ax.axis("off")

    wl = call_list_result["staff_workload"]
    tsum = call_list_result.get("tier_summary", {})
    tier_txt = (
        f"P1={tsum.get('P1', 0)} | P2={tsum.get('P2', 0)} | P3(No Call)={tsum.get('P3', 0)}"
        if tsum
        else ""
    )
    header = (
        f"{hospital_name} — Monday Morning Care-Coordination Call List\n"
        f"Discharge Week: {wk}   |   Calls: {len(selected)}/{cap} ({tier_txt})   |   "
        f"Staff: {wl.get('by_staff_slot', wl['by_role'])}   |   Generated: {ts}"
    )
    fig.text(0.02, 0.955, header, fontsize=9.2, fontweight="bold", va="top")
    fig.text(
        0.02,
        0.015,
        "CLINICAL DECISION SUPPORT ONLY: Synthetic data. 'Model Drivers' are non-causal statistical associations paired with recorded discharge facts; clinician approval required.",
        fontsize=6.8,
        style="italic",
        color="#444444",
    )

    if len(df_csv) == 0:
        ax.text(0.5, 0.5, "No eligible discharges for this week.", ha="center", va="center", fontsize=11)
    else:
        table_data = []
        for _, r in df_csv.iterrows():
            table_data.append([
                str(r["rank"]),
                str(r["call_tier"]),
                str(r["encounter_id"]),
                str(r["patient_id"])[:13],
                f"{float(r['calibrated_risk_score']):.1%}",
                str(r["escalation_flag"]),
                str(r["primary_intervention"])[:29],
                str(r["assigned_staff"])[:16],
                str(r["observed_clinical_facts"])[:38],
                str(r["model_risk_drivers_non_causal"])[:50],
            ])
        col_labels = [
            "#",
            "Tier",
            "Encounter",
            "Patient ID",
            "Risk",
            "Esc",
            "Primary Action",
            "Staff Slot",
            "Recorded Facts",
            "Model Drivers (Non-Causal)",
        ]
        col_widths = [0.026, 0.032, 0.080, 0.085, 0.044, 0.030, 0.160, 0.098, 0.200, 0.245]
        tbl = ax.table(
            cellText=table_data,
            colLabels=col_labels,
            colWidths=col_widths,
            loc="upper center",
            cellLoc="left",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(5.1)
        tbl.scale(1.0, 0.76)
        for (row_idx, _col_idx), cell in tbl.get_celld().items():
            cell.set_linewidth(0.3)
            if row_idx == 0:
                cell.set_facecolor("#1f4e78")
                cell.set_text_props(color="white", fontweight="bold")
            elif row_idx % 2 == 0:
                cell.set_facecolor("#f4f7fa")

    fig.savefig(out_pdf, format="pdf")
    plt.close(fig)
    return out_csv, out_pdf
