import React from "react";
import { useQuery } from "@tanstack/react-query";
import { ShieldCheck, AlertTriangle, Users, ClipboardCheck } from "lucide-react";
import { apiRequest } from "../api/client";

export const StaffPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const staffQ = useQuery({
    queryKey: ["staff", selectedWeek],
    queryFn: () => apiRequest<any>(`/api/v1/staff?week=${encodeURIComponent(selectedWeek)}`),
    enabled: Boolean(selectedWeek),
  });

  if (staffQ.isLoading) return <div className="panel">Loading team workload...</div>;
  if (staffQ.isError) return <div className="banner banner-danger">{(staffQ.error as Error).message}</div>;

  const d = staffQ.data;
  const roles = d.roles_config || {};
  const breakdown: any[] = d.staff_breakdown || [];
  const nurseCfg = roles.nurse || { count: 2, available: true };
  const pharmCfg = roles.pharmacist || { count: 1, available: true };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="banner banner-info" style={{ marginBottom: 0 }}>
        <ShieldCheck size={16} style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>Role Boundaries Protected:</strong> {d.workload_limit_note} If the pharmacist is unavailable, medication reconciliation tasks are safely deferred rather than reassigned to nurses.
        </div>
      </div>

      {/* Team Capacity Overview */}
      <div className="grid-3">
        <div className="panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 15, fontWeight: 600 }}>Ward nurses</strong>
            <span className={`badge ${nurseCfg.available ? "badge-ok" : "badge-warn"}`}>
              {nurseCfg.count} {nurseCfg.available ? "Available" : "Unavailable"}
            </span>
          </div>
          <p style={{ margin: "6px 0 0", fontSize: 13, color: "var(--text-secondary)" }}>
            Responsible for discharge phone outreach, follow-up appointment coordination, and escalation checks.
          </p>
        </div>

        <div className="panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 15, fontWeight: 600 }}>Hospital pharmacist</strong>
            <span className={`badge ${pharmCfg.available ? "badge-ok" : "badge-warn"}`}>
              {pharmCfg.count} {pharmCfg.available ? "Available" : "Unavailable"}
            </span>
          </div>
          <p style={{ margin: "6px 0 0", fontSize: 13, color: "var(--text-secondary)" }}>
            Responsible for medication reconciliation and polypharmacy safety reviews.
          </p>
        </div>

        <div className="panel">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <strong style={{ fontSize: 15, fontWeight: 600 }}>Deferred tasks ({selectedWeek})</strong>
            <span className={`badge ${d.deferred_interventions_count > 0 ? "badge-warn" : "badge-ok"}`}>
              {d.deferred_interventions_count} deferred
            </span>
          </div>
          <p style={{ margin: "6px 0 0", fontSize: 13, color: "var(--text-secondary)" }}>
            Medication tasks held safely for pharmacist review when the pharmacist is unavailable.
          </p>
        </div>
      </div>

      {/* Individual Staff Cards / Table */}
      <div className="panel">
        <div className="panel-header">
          <div>
            <h2 className="panel-title">Outreach Patients vs. Total Tasks ({selectedWeek})</h2>
            <div className="panel-sub">
              One patient may need more than one intervention, so total tasks can exceed unique patients assigned.
            </div>
          </div>
        </div>

        {breakdown.length === 0 ? (
          <div style={{ padding: "24px 0", textAlign: "center", color: "var(--text-muted)", fontSize: 13 }}>
            No staff assignments recorded for {selectedWeek} yet. Build or assign patients in Priority Patients or Care Journey.
          </div>
        ) : (
          <div className="table-wrap">
            <table className="clinical">
              <thead>
                <tr>
                  <th>Team Member</th>
                  <th>Weekly Patient Cap &amp; Load</th>
                  <th>Total Intervention Tasks</th>
                  <th>Pending Tasks</th>
                  <th>Completed (Simulated)</th>
                </tr>
              </thead>
              <tbody>
                {breakdown.map((row) => (
                  <tr key={row.staff_member}>
                    <td style={{ fontWeight: 700 }}>
                      <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
                        {String(row.staff_member).includes("DEFERRED") ? <AlertTriangle size={14} color="var(--warn-700)" /> : <Users size={14} color="var(--teal-700)" />}
                        {row.staff_member}
                      </span>
                    </td>
                    <td className="num">
                      <div>
                        <strong>{row.unique_patients}</strong> / {row.max_weekly_patients ?? "—"} patients{" "}
                        <span className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                          ({row.utilization_pct ?? 0}%)
                        </span>
                      </div>
                      <div style={{ height: 5, width: 110, background: "rgba(24,50,74,0.08)", borderRadius: 99, marginTop: 4, overflow: "hidden" }}>
                        <div style={{ height: "100%", width: `${Math.min(100, row.utilization_pct ?? 0)}%`, background: (row.utilization_pct ?? 0) >= 95 ? "var(--danger)" : "var(--teal-700)" }} />
                      </div>
                    </td>
                    <td className="num">{row.total_tasks} tasks</td>
                    <td className="num">
                      <span className={`badge ${row.pending_tasks > 0 ? "badge-warn" : "badge-neutral"}`}>
                        {row.pending_tasks} pending
                      </span>
                    </td>
                    <td className="num">
                      <span className="badge badge-ok">
                        <ClipboardCheck size={12} /> {row.completed_tasks} completed
                      </span>
                    </td>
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
