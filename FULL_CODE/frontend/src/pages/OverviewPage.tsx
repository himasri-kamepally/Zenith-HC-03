import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ArrowRight, Smartphone, UserPlus } from "lucide-react";
import { apiRequest } from "../api/client";
import type { DashboardResponse, PatientListItem, WeekSummary } from "../api/types";
import { CapacityRing, InfoTooltip, RiskSpectrumBar } from "../components/VisualWidgets";
import { ChartCardHeader, InterventionBarsChart, WeeklyVolumeBarChart } from "../components/LumeraCharts";
import { PatientIntelligenceDrawer } from "../components/PatientIntelligenceDrawer";

export const OverviewPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const navigate = useNavigate();
  const [selectedEnc, setSelectedEnc] = useState<string | null>(null);
  const [reachRate, setReachRate] = useState(75);
  const [rrrPct, setRrrPct] = useState(18);

  const dashQ = useQuery({
    queryKey: ["dashboard", selectedWeek],
    queryFn: () => apiRequest<DashboardResponse>(`/api/v1/dashboard?week=${encodeURIComponent(selectedWeek)}`),
  });

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
  });

  const topPtsQ = useQuery({
    queryKey: ["home-top6", selectedWeek],
    queryFn: () =>
      apiRequest<{ items: PatientListItem[] }>(
        `/api/v1/patients?week=${encodeURIComponent(selectedWeek)}&page=1&page_size=5&sort_desc=true`
      ),
  });

  if (dashQ.isLoading) return <div className="panel">Loading hospital overview...</div>;
  if (dashQ.isError || !dashQ.data) return <div className="banner banner-danger">Unable to load weekly hospital summary.</div>;

  const d = dashQ.data;
  const sw: any = d.staff_workload || {};
  const bySlot = sw.by_staff_slot || {};
  const assignedNonDeferred = Object.entries(bySlot).reduce(
    (acc: number, [slot, cnt]) => (String(slot).includes("DEFERRED") ? acc : acc + Number(cnt || 0)),
    0
  );
  const uniqueAssigned = Object.keys(bySlot).length > 0 ? assignedNonDeferred : d.selected_patient_count;
  const quickAverted = d.scenario_moderate_readmissions_averted_estimate ?? 0;
  const interactiveWeekEstimate = Number(
    (quickAverted * (reachRate / 75) * (rrrPct / 18)).toFixed(2)
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {/* 1-Line Plain-English Summary */}
      <div className="glass-accent rounded-[14px] px-4 py-3 flex items-center justify-between gap-3 flex-wrap text-[13.5px]">
        <span>
          In week <strong className="mono">{d.selected_week}</strong>, Chandrapuri District Hospital discharged{" "}
          <strong className="num">{d.weekly_patient_volume}</strong> unique patients;{" "}
          <strong>{d.weekly_outreach_capacity}</strong> weekly outreach slots are governed across two ward nurses and one pharmacist.
        </span>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button type="button" className="btn btn-sm" onClick={() => navigate("/add-patients")}>
            <UserPlus size={13} /> Add / Import Patients
          </button>
          <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate("/priority-patients")}>
            Open Call List <ArrowRight size={13} />
          </button>
        </div>
      </div>

      {/* 4 KPI Cards with (i) Info Tooltips */}
      <section className="grid-kpi">
        <div className="kpi-card">
          <div className="kpi-label">
            <span>Weekly Discharges</span>
            <InfoTooltip label="Unique patient entities vs total encounters discharged during the selected Monday-to-Sunday window." />
          </div>
          <div className="kpi-value">{d.weekly_patient_volume}</div>
          <div className="kpi-sub">{d.weekly_encounter_volume} stay records in week</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Outreach Capacity</span>
            <InfoTooltip label="Maximum unique patients the 2 nurses and 1 pharmacist can contact per week." />
          </div>
          <div className="kpi-value">{d.selected_patient_count} / {d.weekly_outreach_capacity}</div>
          <div className="kpi-sub">{uniqueAssigned} assigned · Non-displacement active</div>
        </div>

        <div className="kpi-card">
          <div className="kpi-label">
            <span>Reviews &amp; Safety Flags</span>
            <InfoTooltip label="Pending clinical recommendations and LAMA/critical-lab escalation checks awaiting reviewer sign-off." />
          </div>
          <div className="kpi-value" style={{ color: d.pending_escalations > 0 ? "#C96A52" : "#18324A" }}>
            {d.pending_review_interventions}
          </div>
          <div className="kpi-sub">{d.pending_escalations} safety escalations flagged</div>
        </div>

        <div className="kpi-card glass-accent">
          <div className="kpi-label">
            <span>Est. Weekly Averted</span>
            <InfoTooltip label="Hypothetical scenario estimate assuming moderate contact reach (75%) and relative risk reduction (18%)." />
          </div>
          <div className="kpi-value" style={{ color: "#287C78" }}>~{quickAverted.toFixed(2)}</div>
          <div className="kpi-sub">Hypothetical moderate scenario</div>
        </div>
      </section>

      {/* 2-Column Recharts Visualizations */}
      <section className="grid-2">
        <div className="panel">
          <ChartCardHeader
            title="Weekly discharges across 26 test weeks"
            subtitle="Selected week highlighted in teal (#287C78) across unique discharged patient entities."
            right={<span className="badge badge-neutral mono">{d.selected_week}</span>}
          />
          <WeeklyVolumeBarChart weeks={weeksQ.data?.weeks || []} selectedWeek={d.selected_week} />
        </div>

        <div className="panel">
          <ChartCardHeader
            title={`Care coordination actions in ${d.selected_week}`}
            subtitle="Primary and secondary nurse/pharmacist recommendations generated from clinical discharge rules."
          />
          <InterventionBarsChart items={d.intervention_distribution || []} />
        </div>
      </section>

      {/* Proportional Stacked Tier Bar + Capacity Ring */}
      <section className="grid-asym-top">
        <div className="panel flex flex-col justify-between gap-4">
          <div>
            <h2 className="panel-title">Calibrated 30-day readmission risk distribution</h2>
            <p className="panel-sub">Proportional spread across {d.weekly_encounter_volume} discharges using frozen CatBoost scores.</p>
          </div>
          <RiskSpectrumBar bins={d.risk_distribution || []} />
        </div>

        <div className="panel flex flex-col justify-between gap-3">
          <CapacityRing selected={d.selected_patient_count} capacity={d.weekly_outreach_capacity} />
          <div className="flex gap-2">
            <button type="button" className="btn btn-primary btn-sm flex-1 justify-center" onClick={() => navigate("/priority-patients")}>
              Review Priority Queue <ArrowRight size={13} />
            </button>
            <button type="button" className="btn btn-sm" onClick={() => navigate("/recovery-monitoring")}>
              Recovery
            </button>
          </div>
        </div>
      </section>

      {/* Top-5 Priority Preview + Interactive Estimator + Planned Integration */}
      <section className="grid-asym-bottom">
        <div className="panel" style={{ padding: "20px 0 8px" }}>
          <div style={{ padding: "0 24px 12px", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <div>
              <h2 className="panel-title">Top 5 highest-risk discharges this week</h2>
              <div className="panel-sub">Click any patient row to open their TreeSHAP breakdown &amp; care actions</div>
            </div>
            <button type="button" className="btn btn-sm" onClick={() => navigate("/priority-patients")}>
              Full list
            </button>
          </div>

          <div style={{ overflowX: "auto" }}>
            <table className="clinical">
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Encounter</th>
                  <th>Patient &amp; ward</th>
                  <th>Primary action</th>
                  <th>30-day risk</th>
                </tr>
              </thead>
              <tbody>
                {(topPtsQ.data?.items || []).map((pt, idx) => (
                  <tr key={pt.encounter_id} onClick={() => setSelectedEnc(pt.encounter_id)} style={{ cursor: "pointer" }}>
                    <td className="mono" style={{ fontWeight: 500 }}>#{idx + 1}</td>
                    <td className="mono" style={{ color: "var(--accent)", fontWeight: 600 }}>{pt.encounter_id}</td>
                    <td>
                      <div>{pt.age} yrs, {pt.sex} · {pt.department}</div>
                      <div className="mono" style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>Dx {pt.primary_dx_norm}</div>
                    </td>
                    <td style={{ color: "var(--ink-secondary)" }}>{pt.primary_intervention}</td>
                    <td className="mono" style={{ fontWeight: 600, color: pt.calibrated_risk_score >= 0.2 ? "var(--danger)" : "var(--warn)" }}>
                      {(pt.calibrated_risk_score * 100).toFixed(1)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          {/* Interactive Estimator */}
          <div className="panel">
            <h2 className="panel-title">Interactive weekly estimator</h2>
            <div className="panel-sub">Hypothetical scenario sensitivity (not observed outcomes)</div>
            <div style={{ display: "flex", flexDirection: "column", gap: 10, marginTop: 12 }}>
              <label style={{ fontSize: 12.5, fontWeight: 500 }}>
                Contact success: <strong className="num">{reachRate}%</strong>
                <input type="range" min={40} max={95} value={reachRate} onChange={(e) => setReachRate(Number(e.target.value))} style={{ width: "100%" }} />
              </label>
              <label style={{ fontSize: 12.5, fontWeight: 500 }}>
                Assumed risk reduction: <strong className="num">{rrrPct}%</strong>
                <input type="range" min={5} max={35} value={rrrPct} onChange={(e) => setRrrPct(Number(e.target.value))} style={{ width: "100%" }} />
              </label>
              <div className="glass-subtle rounded-[12px] p-3 flex justify-between items-center">
                <span style={{ fontSize: 12.5, color: "#526575" }}>Weekly averted estimate</span>
                <strong className="num" style={{ fontSize: 18, color: "#287C78" }}>~{interactiveWeekEstimate}</strong>
              </div>
            </div>
          </div>

          {/* Planned Integration Card */}
          <div className="panel flex items-start gap-3">
            <span className="p-2 rounded-lg bg-[#E3EFF5] text-[#18324A] shrink-0">
              <Smartphone size={16} />
            </span>
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <strong style={{ fontSize: 13.5 }}>iOS Apple HealthKit Parity</strong>
                <span className="badge badge-neutral text-[11px]">Planned integration — Not active</span>
              </div>
              <div style={{ fontSize: 12, color: "#526575", marginTop: 3 }}>
                Contract interface stub prepared (`HealthKitContractStub`). Android BLE &amp; Health Connect adapters are active under Recovery monitoring.
              </div>
            </div>
          </div>
        </div>
      </section>

      <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>{d.data_distinction_notice}</div>
      <PatientIntelligenceDrawer encounterId={selectedEnc} onClose={() => setSelectedEnc(null)} />
    </div>
  );
};
