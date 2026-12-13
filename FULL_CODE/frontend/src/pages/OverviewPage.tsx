import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { ClipboardList, AlertTriangle } from "lucide-react";
import { apiRequest } from "../api/client";
import type { DashboardResponse, WeekSummary } from "../api/types";
import { SimpleBars } from "../components/SimpleBars";

export const OverviewPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const dashQ = useQuery({
    queryKey: ["dashboard", selectedWeek],
    queryFn: () => apiRequest<DashboardResponse>(`/api/v1/dashboard?week=${encodeURIComponent(selectedWeek)}`),
    enabled: Boolean(selectedWeek),
  });

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
  });

  if (dashQ.isLoading) return <div className="panel">Loading operations overview...</div>;
  if (dashQ.isError) return <div className="banner banner-danger">{(dashQ.error as Error).message}</div>;
  const d = dashQ.data!;

  return (
    <div>
      <div className="banner banner-info">
        <span>{d.data_distinction_notice}</span>
      </div>

      <div className="grid-kpi">
        <div className="kpi-card">
          <div className="kpi-label">Weekly Unique Patients</div>
          <div className="kpi-value">{d.weekly_patient_volume}</div>
          <div className="kpi-sub">{d.weekly_encounter_volume} total encounters</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Selected for Outreach</div>
          <div className="kpi-value">
            {d.selected_patient_count} / {d.weekly_outreach_capacity}
          </div>
          <div className="kpi-sub">Remaining capacity: {d.remaining_capacity}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Pending Review / Assigned</div>
          <div className="kpi-value">
            {d.pending_review_interventions} / {d.assigned_interventions}
          </div>
          <div className="kpi-sub">Deferred: {d.deferred_interventions} · Approved: {d.approved_interventions}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Simulated Contacts / Done</div>
          <div className="kpi-value">
            {d.simulated_contact_attempts} / {d.completed_simulated_interventions}
          </div>
          <div className="kpi-sub">Clinician escalations: {d.pending_escalations}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Expected Events (Selected)</div>
          <div className="kpi-value">{d.expected_readmissions_among_selected_predicted}</div>
          <div className="kpi-sub">Mod. averted est: {d.scenario_moderate_readmissions_averted_estimate}</div>
        </div>
      </div>

      <div style={{ marginBottom: 14, display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
        <Link to="/call-list" className="btn btn-primary">
          <ClipboardList size={15} /> Open Monday Morning Call List ({d.selected_week})
        </Link>
        {d.pending_escalations > 0 && (
          <span className="badge badge-danger">
            <AlertTriangle size={12} /> {d.pending_escalations} clinical safety escalation flags in week
          </span>
        )}
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Intervention Distribution ({d.selected_week})</h2>
          </div>
          <SimpleBars
            items={(d.intervention_distribution || []).map((x) => ({ label: x.category, value: x.cnt }))}
          />
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Calibrated Risk Distribution ({d.selected_week})</h2>
          </div>
          <SimpleBars
            items={(d.risk_distribution || []).map((x) => ({ label: x.bin, value: x.cnt }))}
            color="var(--navy-800)"
          />
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Workflow Status Distribution ({d.selected_week})</h2>
          </div>
          <SimpleBars
            items={(d.workflow_status_distribution || []).map((x) => ({ label: x.status, value: x.count }))}
            color="#334155"
          />
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Recent Weekly Discharge Volume (Last 8 Weeks)</h2>
          </div>
          <SimpleBars
            items={(weeksQ.data?.weeks || []).slice(-8).map((w) => ({ label: w.week, value: w.n_unique_entities }))}
            color="var(--teal-700)"
          />
        </div>
      </div>
    </div>
  );
};
