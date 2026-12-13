import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ArrowRight } from "lucide-react";
import { apiRequest } from "../api/client";
import type { DashboardResponse, PatientListItem, WeekSummary } from "../api/types";
import { SimpleBars } from "../components/SimpleBars";
import { CapacityRing, RiskSpectrumBar, WeeklyTrendChart } from "../components/VisualWidgets";
import { PatientIntelligenceDrawer } from "../components/PatientIntelligenceDrawer";

export const OverviewPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const navigate = useNavigate();
  const [selectedEnc, setSelectedEnc] = useState<string | null>(null);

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
        `/api/v1/patients?week=${encodeURIComponent(selectedWeek)}&page=1&page_size=6&sort_desc=true`
      ),
  });

  if (dashQ.isLoading) return <div className="panel">Loading hospital overview...</div>;
  if (dashQ.isError || !dashQ.data) return <div className="banner banner-danger">Unable to load weekly hospital summary.</div>;

  const d = dashQ.data;
  const sw = d.staff_workload || {};
  const uniqueAssigned = Object.values(sw).reduce((acc: number, v: any) => acc + (v?.unique_patients ?? 0), 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Asymmetric Top Row: 26-Week Hospital Discharge Context (2fr) + Monday Outreach Plan (1fr) */}
      <section className="grid-asym-top">
        <div className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 16 }}>
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
              <h2 className="panel-title">Weekly discharges across 26 hospital weeks</h2>
              <span className="mono" style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                Selected week {d.selected_week}: {d.weekly_patient_volume} patients
              </span>
            </div>
            <p className="panel-sub">
              {d.weekly_patient_volume} unique patients were discharged in {d.selected_week}. Highlighted bar marks the active week.
            </p>
          </div>

          <WeeklyTrendChart weeks={weeksQ.data?.weeks || []} selectedWeek={d.selected_week} />

          <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 14 }}>
            <div style={{ fontSize: 12.5, fontWeight: 500, color: "var(--ink-secondary)", marginBottom: 8 }}>
              Readmission risk distribution ({d.weekly_encounter_volume} discharges in {d.selected_week})
            </div>
            <RiskSpectrumBar bins={d.risk_distribution || []} />
          </div>
        </div>

        <div className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 16 }}>
          <div>
            <h2 className="panel-title">Monday outreach plan</h2>
            <p className="panel-sub">Two ward nurses and one pharmacist can reach up to {d.weekly_outreach_capacity} patients per week.</p>
          </div>

          <div style={{ padding: "14px 16px", background: "var(--paper-subtle)", border: "1px solid var(--hairline)", borderRadius: 10 }}>
            <CapacityRing selected={d.selected_patient_count} capacity={d.weekly_outreach_capacity} />
          </div>

          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ display: "flex", justifyContent: "space-between", padding: "8px 0", borderBottom: "1px solid var(--hairline)", fontSize: 13 }}>
              <span style={{ color: "var(--ink-secondary)" }}>Recommendations awaiting review</span>
              <strong className="num">{d.pending_review_interventions}</strong>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", padding: "8px 0", borderBottom: "1px solid var(--hairline)", fontSize: 13 }}>
              <span style={{ color: "var(--ink-secondary)" }}>Safety escalations flagged</span>
              <strong className="num" style={{ color: d.pending_escalations > 0 ? "var(--danger)" : "inherit" }}>{d.pending_escalations}</strong>
            </div>
            <div style={{ display: "flex", justifyContent: "space-between", padding: "8px 0", fontSize: 13 }}>
              <span style={{ color: "var(--ink-secondary)" }}>Patients assigned (simulated)</span>
              <strong className="num">{uniqueAssigned}</strong>
            </div>
          </div>

          <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
            <button type="button" className="btn btn-primary" style={{ flex: 1, justifyContent: "center" }} onClick={() => navigate("/priority-patients")}>
              Review priority patients <ArrowRight size={14} />
            </button>
            <button type="button" className="btn" onClick={() => navigate("/care-journey")}>
              Care journey
            </button>
          </div>
        </div>
      </section>

      {/* Asymmetric Bottom Row: Monday Action Queue (1.5fr) + Care Needs & Impact (1fr) */}
      <section className="grid-asym-bottom">
        <div className="panel" style={{ padding: "20px 0 8px" }}>
          <div style={{ padding: "0 24px 12px", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <div>
              <h2 className="panel-title">Highest-risk discharges this week</h2>
              <div className="panel-sub">Select a patient row to open their four-question care summary</div>
            </div>
            <button type="button" className="btn btn-sm" onClick={() => navigate("/priority-patients")}>
              View full list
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

        <div className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 16 }}>
          <div>
            <h2 className="panel-title">Care needs in {d.selected_week}</h2>
            <div className="panel-sub" style={{ marginBottom: 14 }}>Top clinical coordination actions recommended this week</div>
            <SimpleBars
              items={(d.intervention_distribution || []).slice(0, 5).map((x) => ({
                label: x.category,
                value: x.cnt,
                hint: `${x.cnt} stays`,
              }))}
            />
          </div>

          <div style={{ paddingTop: 14, borderTop: "1px solid var(--hairline)", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
            <div>
              <div style={{ fontSize: 12.5, color: "var(--ink-muted)" }}>Hypothetical moderate scenario</div>
              <div style={{ fontSize: 15, fontWeight: 600 }} className="num">
                ~{d.scenario_moderate_readmissions_averted_estimate} readmissions potentially averted
              </div>
            </div>
            <button type="button" className="btn btn-sm" onClick={() => navigate("/insights")}>
              Insights
            </button>
          </div>
        </div>
      </section>

      <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>
        {d.data_distinction_notice}
      </div>

      <PatientIntelligenceDrawer encounterId={selectedEnc} onClose={() => setSelectedEnc(null)} />
    </div>
  );
};
