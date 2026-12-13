import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRight, Info } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { PatientIntelligenceDrawer } from "../components/PatientIntelligenceDrawer";

const JOURNEY_STAGES = [
  { key: "pending_review", label: "1. Needs Review", desc: "Awaiting clinician sign-off" },
  { key: "approved", label: "2. Ready to Assign", desc: "Approved for outreach" },
  { key: "assigned", label: "3. Assigned", desc: "With nurse or pharmacist" },
  { key: "contact_attempted", label: "4. Outreach Active", desc: "Call or contact in progress" },
  { key: "escalated", label: "5. Escalated / Follow-up", desc: "Needs extra clinical attention" },
  { key: "completed", label: "6. Completed", desc: "Care coordination finished" },
];

const FRIENDLY_STATUS: Record<string, { label: string; cls: string }> = {
  pending_review: { label: "Needs Review", cls: "badge-warn" },
  approved: { label: "Ready to Assign", cls: "badge-teal" },
  assigned: { label: "Assigned", cls: "badge-neutral" },
  contact_attempted: { label: "Outreach Active", cls: "badge-teal" },
  contact_unsuccessful: { label: "Retry Needed", cls: "badge-warn" },
  contact_completed: { label: "Contacted", cls: "badge-ok" },
  follow_up_arranged: { label: "Follow-up Scheduled", cls: "badge-ok" },
  escalated: { label: "Escalated", cls: "badge-danger" },
  deferred: { label: "Deferred", cls: "badge-warn" },
  completed: { label: "Completed", cls: "badge-ok" },
  closed: { label: "Closed", cls: "badge-neutral" },
};

export const WorkflowPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const [stageFilter, setStageFilter] = useState("");
  const [roleFilter, setRoleFilter] = useState("");
  const [selectedEnc, setSelectedEnc] = useState<string | null>(null);

  const qParams = new URLSearchParams({ page: "1", page_size: "60", week: selectedWeek });
  if (stageFilter) qParams.set("status", stageFilter);
  if (roleFilter) qParams.set("role", roleFilter);

  const intQ = useQuery({
    queryKey: ["interventions", selectedWeek, stageFilter, roleFilter],
    queryFn: () => apiRequest<{ total: number; items: any[] }>(`/api/v1/interventions?${qParams.toString()}`),
  });

  const actMut = useMutation({
    mutationFn: ({ recId, action, staff, reason }: { recId: string; action: string; staff?: string; reason?: string }) =>
      apiRequest(`/api/v1/interventions/${encodeURIComponent(recId)}/action`, {
        method: "POST",
        body: JSON.stringify({ action, assigned_staff: staff, reason, note: "Care Journey step update" }),
      }),
    onSuccess: () => {
      pushToast("Care journey step saved (simulated).", "ok");
      qc.invalidateQueries({ queryKey: ["interventions"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Action failed", "error"),
  });

  const stageCounts = useMemo(() => {
    const map: Record<string, number> = {};
    for (const item of intQ.data?.items || []) {
      map[item.status] = (map[item.status] || 0) + 1;
    }
    return map;
  }, [intQ.data]);

  const getNextStep = (item: any): { label: string; action: string; staff?: string; perm: string } | null => {
    const st = item.status;
    if (st === "pending_review") return { label: "Approve", action: "approve", perm: "intervention:approve" };
    if (st === "approved") {
      const staff = item.responsible_role === "pharmacist" ? "Pharmacist-1" : "Nurse-1";
      return { label: `Assign ${staff}`, action: "assign", staff, perm: "staff:assign" };
    }
    if (st === "assigned" || st === "contact_unsuccessful") return { label: "Log Outreach", action: "contact_attempted", perm: "workflow:write" };
    if (st === "contact_attempted" || st === "contact_completed" || st === "follow_up_arranged") {
      return { label: "Complete", action: "complete", perm: "workflow:write" };
    }
    return null;
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      <div className="banner banner-info" style={{ marginBottom: 0 }}>
        <Info size={16} style={{ flexShrink: 0, marginTop: 2 }} />
        <div>
          <strong>Simulated Care Coordination Journey:</strong> Track how each patient moves from review to completed outreach. All workflow actions are simulated in this prototype and logged to the audit history.
        </div>
      </div>

      {/* Visual Progression Pipeline */}
      <div className="journey-rail" role="group" aria-label="Filter by care journey stage">
        {JOURNEY_STAGES.map((st) => {
          const active = stageFilter === st.key;
          return (
            <button
              key={st.key}
              type="button"
              className={`journey-step ${active ? "active" : ""}`}
              onClick={() => setStageFilter(active ? "" : st.key)}
            >
              <div style={{ fontSize: 12, fontWeight: 700, color: active ? "var(--teal-700)" : "var(--text-primary)" }}>
                {st.label}
              </div>
              <div style={{ fontSize: 19, fontWeight: 700, margin: "3px 0" }} className="num">
                {stageCounts[st.key] ?? 0}
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>{st.desc}</div>
            </button>
          );
        })}
      </div>

      {/* Filter Bar */}
      <div className="panel" style={{ padding: "12px 16px", display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <div style={{ display: "flex", gap: 10, alignItems: "center", flexWrap: "wrap" }}>
          <label style={{ fontSize: 12.5, fontWeight: 600 }}>
            Responsible Role:{" "}
            <select className="select" value={roleFilter} onChange={(e) => setRoleFilter(e.target.value)}>
              <option value="">All Roles</option>
              <option value="nurse">Nurse</option>
              <option value="pharmacist">Pharmacist</option>
              <option value="clinician">Clinician / Reviewer</option>
            </select>
          </label>
          {(stageFilter || roleFilter) && (
            <button type="button" className="btn btn-sm" onClick={() => { setStageFilter(""); setRoleFilter(""); }}>
              Show All Stages
            </button>
          )}
        </div>
        <span style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
          Showing <strong>{intQ.data?.items.length ?? 0}</strong> of {intQ.data?.total ?? 0} recommendations
        </span>
      </div>

      {/* Queue */}
      <div className="table-wrap">
        <table className="clinical">
          <thead>
            <tr>
              <th>Patient Stay</th>
              <th>Recommended Care Action</th>
              <th>Assigned Role / Staff</th>
              <th>Current Stage</th>
              <th>Next Step (Simulated)</th>
            </tr>
          </thead>
          <tbody>
            {intQ.isLoading ? (
              <tr><td colSpan={5} style={{ textAlign: "center", padding: 24 }}>Loading care journey...</td></tr>
            ) : (intQ.data?.items || []).length === 0 ? (
              <tr><td colSpan={5} style={{ textAlign: "center", padding: 24, color: "var(--text-muted)" }}>No patients in this stage for {selectedWeek}.</td></tr>
            ) : (
              (intQ.data?.items || []).map((item) => {
                const st = FRIENDLY_STATUS[item.status] || { label: item.status, cls: "badge-neutral" };
                const next = getNextStep(item);
                let triggerSummary = "";
                try {
                  const arr = JSON.parse(item.triggering_facts_json || "[]");
                  triggerSummary = arr[0] || "";
                } catch {
                  triggerSummary = "";
                }
                return (
                  <tr key={item.recommendation_id}>
                    <td>
                      <button
                        type="button"
                        className="btn btn-sm"
                        style={{ border: "none", padding: 0, background: "transparent", color: "var(--teal-700)", fontWeight: 700 }}
                        onClick={() => setSelectedEnc(item.encounter_id)}
                      >
                        <span className="mono">{item.encounter_id}</span>
                      </button>
                      <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                        {triggerSummary || item.rule_id}
                      </div>
                    </td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{item.category}</div>
                      <div style={{ fontSize: 12, color: "var(--text-secondary)", maxWidth: 320 }}>{item.reason}</div>
                    </td>
                    <td>
                      <span className="badge badge-neutral">
                        {item.assigned_staff || `Unassigned (${item.responsible_role})`}
                      </span>
                    </td>
                    <td>
                      <span className={`badge ${st.cls}`}>{st.label}</span>
                    </td>
                    <td>
                      <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                        {next && hasPermission(next.perm) ? (
                          <button
                            type="button"
                            className="btn btn-primary btn-sm"
                            onClick={() => actMut.mutate({ recId: item.recommendation_id, action: next.action, staff: next.staff })}
                          >
                            {next.label} <ArrowRight size={12} />
                          </button>
                        ) : (
                          <span style={{ fontSize: 12, color: "var(--text-muted)" }}>
                            {next ? `Requires ${next.perm.split(":")[0]} role` : "No further action"}
                          </span>
                        )}
                        <button type="button" className="btn btn-sm" onClick={() => setSelectedEnc(item.encounter_id)}>
                          View Story
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <PatientIntelligenceDrawer encounterId={selectedEnc} onClose={() => setSelectedEnc(null)} />
    </div>
  );
};
