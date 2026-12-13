import React from "react";
import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "../api/client";

export const StaffPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const staffQ = useQuery({
    queryKey: ["staff", selectedWeek],
    queryFn: () => apiRequest<any>(`/api/v1/staff?week=${encodeURIComponent(selectedWeek)}`),
    enabled: Boolean(selectedWeek),
  });

  if (staffQ.isLoading) return <div className="panel">Loading staff &amp; workload summary...</div>;
  if (staffQ.isError) return <div className="banner banner-danger">{(staffQ.error as Error).message}</div>;
  const d = staffQ.data;
  const roles = d.roles_config || {};

  return (
    <div>
      <div className="banner banner-info">
        <span>{d.workload_limit_note} Pharmacist medication reconciliation is deferred (never reassigned to nurses) if the pharmacist is unavailable.</span>
      </div>

      <div className="grid-kpi">
        {Object.entries(roles).map(([key, cfg]: [string, any]) => (
          <div key={key} className="kpi-card">
            <div className="kpi-label">{cfg.label || key}</div>
            <div className="kpi-value">
              {cfg.count} · {cfg.available ? "Available" : "Unavailable"}
            </div>
            <div className="kpi-sub">
              {key === "pharmacist" ? "Eligible for medication reconciliation" : "Eligible for outreach, follow-up & escalation"}
            </div>
          </div>
        ))}
        <div className="kpi-card">
          <div className="kpi-label">Deferred Interventions ({selectedWeek})</div>
          <div className="kpi-value">{d.deferred_interventions_count}</div>
          <div className="kpi-sub">Pending professional review</div>
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Assigned Workload Breakdown ({selectedWeek})</h2>
        </div>
        {d.assignments?.length === 0 ? (
          <div style={{ color: "var(--text-muted)", fontSize: 12.5 }}>
            No interventions have been explicitly assigned to staff slots yet for this week. Assign tasks in the Care Workflow or Monday Call List.
          </div>
        ) : (
          <div className="table-wrap">
            <table className="clinical">
              <thead>
                <tr>
                  <th>Staff Slot</th>
                  <th>Status</th>
                  <th>Unique Patients</th>
                  <th>Total Tasks</th>
                </tr>
              </thead>
              <tbody>
                {d.assignments.map((a: any, i: number) => (
                  <tr key={i}>
                    <td className="mono">{a.assigned_staff}</td>
                    <td>{a.status}</td>
                    <td className="mono">{a.unique_patients}</td>
                    <td className="mono">{a.tasks}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
