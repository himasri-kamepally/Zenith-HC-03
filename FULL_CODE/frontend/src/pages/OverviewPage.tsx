import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ArrowRight, AlertTriangle } from "lucide-react";
import { apiRequest } from "../api/client";
import type { DashboardResponse, PatientListItem, WeekSummary } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { CapacityRing, RiskHistogramChart, WeeklyTrendChart } from "../components/VisualWidgets";
import { PatientIntelligenceDrawer } from "../components/PatientIntelligenceDrawer";
import { CountUp, SkeletonPanel, SpotlightCard } from "../components/reactbits/MotionPrimitives";

export const OverviewPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [selectedEnc, setSelectedEnc] = useState<string | null>(null);
  const isOffline = Boolean(user?.offlineMode);

  const dashQ = useQuery({
    queryKey: ["dashboard", selectedWeek],
    queryFn: () => apiRequest<DashboardResponse>(`/api/v1/dashboard?week=${encodeURIComponent(selectedWeek)}`),
    enabled: !isOffline,
  });

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
    enabled: !isOffline,
  });

  const topPtsQ = useQuery({
    queryKey: ["home-top6", selectedWeek],
    queryFn: () =>
      apiRequest<{ items: PatientListItem[] }>(
        `/api/v1/patients?week=${encodeURIComponent(selectedWeek)}&page=1&page_size=6&sort_desc=true`
      ),
    enabled: !isOffline,
  });

  if (isOffline) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        <div className="banner banner-warn" role="status">
          <AlertTriangle size={18} style={{ flexShrink: 0, marginTop: 2 }} />
          <div>
            <strong>Backend Offline — Read-Only Navigation Mode</strong>
            <div style={{ marginTop: 4 }}>
              The local FastAPI server (<code>127.0.0.1:8000</code>) is unreachable. Live encounters, predicted risk scores, and TreeSHAP explanations require the running backend.
            </div>
          </div>
        </div>
        <div className="grid-kpi">
          <SpotlightCard className="kpi-card">
            <div className="kpi-label">Backend Status</div>
            <div className="kpi-value" style={{ fontSize: 20, color: "var(--warn)" }}>Offline</div>
            <div className="kpi-sub">Expected at 127.0.0.1:8000</div>
          </SpotlightCard>
          <SpotlightCard className="kpi-card">
            <div className="kpi-label">Weekly Outreach Capacity</div>
            <div className="kpi-value">50</div>
            <div className="kpi-sub">2 ward nurses · 1 pharmacist</div>
          </SpotlightCard>
        </div>
      </div>
    );
  }

  if (dashQ.isLoading) {
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
        <div className="grid-kpi">
          <SkeletonPanel lines={2} />
          <SkeletonPanel lines={2} />
          <SkeletonPanel lines={2} />
          <SkeletonPanel lines={2} />
        </div>
        <SkeletonPanel lines={5} height={260} />
      </div>
    );
  }

  if (dashQ.isError || !dashQ.data) {
    return (
      <div className="banner banner-danger" role="alert">
        <AlertTriangle size={16} style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>Unable to load overview.</strong>{" "}
          {(dashQ.error as Error)?.message || "Ensure the local FastAPI backend is running."}
        </div>
      </div>
    );
  }

  const d = dashQ.data;
  const activeWeekMeta = (weeksQ.data?.weeks || []).find((w) => w.week === d.selected_week);
  const avgRiskPct = activeWeekMeta ? activeWeekMeta.mean_calibrated_risk * 100 : 0;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {/* 4 Focused KPI Cards */}
      <section className="grid-kpi" aria-label="Overview key metrics">
        <SpotlightCard className="kpi-card">
          <div className="kpi-label">Total Encounters Indexed</div>
          <div className="kpi-value">
            <CountUp to={d.total_discharge_encounters} />
          </div>
          <div className="kpi-sub">
            {d.unique_inferred_entities.toLocaleString()} unique patients · {d.weekly_encounter_volume} enc ({d.weekly_patient_volume} pts) in {d.selected_week}
          </div>
        </SpotlightCard>

        <SpotlightCard className="kpi-card">
          <div className="kpi-label">High-Priority Patients</div>
          <div className="kpi-value">
            <CountUp to={d.selected_patient_count} />
          </div>
          <div className="kpi-sub">
            Unique patient top-50 list · {d.pending_escalations} safety escalations
          </div>
        </SpotlightCard>

        <SpotlightCard className="kpi-card">
          <div className="kpi-label">Average Predicted Risk</div>
          <div className="kpi-value">
            <CountUp to={avgRiskPct} decimals={1} suffix="%" />
          </div>
          <div className="kpi-sub">
            Calibrated mean ({d.weekly_encounter_volume} encounters in {d.selected_week})
          </div>
        </SpotlightCard>

        <SpotlightCard className="kpi-card">
          <div className="kpi-label">Weekly Outreach Capacity</div>
          <div className="kpi-value">
            <CountUp to={d.weekly_outreach_capacity} />
          </div>
          <div className="kpi-sub">
            {d.selected_patient_count}/{d.weekly_outreach_capacity} allocated · {d.remaining_capacity} remaining
          </div>
        </SpotlightCard>
      </section>

      {/* Balanced Two-Column Overview Layout */}
      <section className="grid-asym-top" style={{ alignItems: "stretch" }}>
        {/* LEFT: Full-width 26-Week Discharge Volume */}
        <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 16 }}>
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
              <h2 className="panel-title">Weekly Discharge Volume (26 Weeks)</h2>
              <span className="mono" style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                {d.selected_week}: {d.weekly_encounter_volume} encounters ({d.weekly_patient_volume} unique patients)
              </span>
            </div>
            <p className="panel-sub" style={{ marginTop: 4 }}>
              Actual weekly encounter counts across the 26-week evaluation cohort. Hover any bar for encounter, patient, and escalation counts.
            </p>
          </div>

          <WeeklyTrendChart weeks={weeksQ.data?.weeks || []} selectedWeek={d.selected_week} />
        </SpotlightCard>

        {/* RIGHT: Risk Distribution + Weekly Outreach Allocation */}
        <div style={{ display: "flex", flexDirection: "column", gap: 16, justifyContent: "space-between" }}>
          <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "baseline", gap: 8 }}>
              <h2 className="panel-title">Risk Distribution ({d.selected_week})</h2>
              <span className="mono" style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>
                {d.weekly_encounter_volume} encounters
              </span>
            </div>
            <RiskHistogramChart
              bins={d.risk_distribution || []}
              totalLabel={`Selected week: ${d.weekly_encounter_volume} discharge encounters`}
            />
          </SpotlightCard>

          <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div>
                <h2 className="panel-title">Weekly Outreach Allocation</h2>
                <p className="panel-sub">Patient-level ranking capped at {d.weekly_outreach_capacity} unique patients/week.</p>
              </div>
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn btn-primary btn-sm" onClick={() => navigate("/call-list")}>
                  Priority Call List <ArrowRight size={13} />
                </button>
                <button type="button" className="btn btn-sm" onClick={() => navigate("/patients")}>
                  All Patients
                </button>
              </div>
            </div>

            <div style={{ padding: "12px 14px", background: "rgba(179, 201, 214, 0.14)", border: "1px solid var(--hairline)", borderRadius: 10 }}>
              <CapacityRing selected={d.selected_patient_count} capacity={d.weekly_outreach_capacity} />
            </div>
          </SpotlightCard>
        </div>
      </section>

      {/* Compact Priority Call-List Preview */}
      <SpotlightCard className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12, gap: 12, flexWrap: "wrap" }}>
          <div>
            <h2 className="panel-title">Highest-Risk Discharges ({d.selected_week})</h2>
            <p className="panel-sub">Top 6 encounters by calibrated 30-day risk. Click any row to open the Patient Care Summary.</p>
          </div>
          <button type="button" className="btn btn-sm" onClick={() => navigate("/call-list")}>
            Full Top-50 Call List <ArrowRight size={13} />
          </button>
        </div>

        <div className="table-wrap">
          <table className="clinical">
            <thead>
              <tr>
                <th>Encounter ID</th>
                <th>Patient ID</th>
                <th>Age / Sex</th>
                <th>Department</th>
                <th>Primary Dx</th>
                <th>Predicted Risk</th>
                <th>Suggested Intervention</th>
              </tr>
            </thead>
            <tbody>
              {(topPtsQ.data?.items || []).map((p) => (
                <tr key={p.encounter_id} className="clickable" onClick={() => setSelectedEnc(p.encounter_id)}>
                  <td className="mono" style={{ fontWeight: 600 }}>{p.encounter_id}</td>
                  <td className="mono" style={{ color: "var(--ink-secondary)" }}>{p.patient_id}</td>
                  <td>{p.age} / {p.sex}</td>
                  <td>{p.department}</td>
                  <td className="mono">{p.primary_dx_norm}</td>
                  <td className="mono" style={{ fontWeight: 600 }}>{(p.calibrated_risk_score * 100).toFixed(1)}%</td>
                  <td>{p.primary_intervention}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </SpotlightCard>

      <PatientIntelligenceDrawer encounterId={selectedEnc} onClose={() => setSelectedEnc(null)} />
    </div>
  );
};
