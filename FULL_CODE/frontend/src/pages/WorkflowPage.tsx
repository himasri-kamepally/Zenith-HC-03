import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

const STATUS_TABS = [
  "",
  "pending_review",
  "approved",
  "assigned",
  "contact_attempted",
  "deferred",
  "escalated",
  "completed",
  "closed",
];

export const WorkflowPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState("");
  const [assignStaff, setAssignStaff] = useState("Nurse-1");
  const [note, setNote] = useState("");

  const ivQ = useQuery({
    queryKey: ["interventions", selectedWeek, statusFilter],
    queryFn: () => {
      const q = new URLSearchParams({ week: selectedWeek, page_size: "50" });
      if (statusFilter) q.set("status", statusFilter);
      return apiRequest<{ total: number; items: any[] }>(`/api/v1/interventions?${q.toString()}`);
    },
    enabled: Boolean(selectedWeek),
  });

  const actMut = useMutation({
    mutationFn: ({ recId, action, staff, reason }: { recId: string; action: string; staff?: string; reason?: string }) =>
      apiRequest(`/api/v1/interventions/${encodeURIComponent(recId)}/action`, {
        method: "POST",
        body: JSON.stringify({ action, assigned_staff: staff, reason, note }),
      }),
    onSuccess: () => {
      pushToast("Simulated workflow action recorded.", "ok");
      setNote("");
      qc.invalidateQueries({ queryKey: ["interventions"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
      qc.invalidateQueries({ queryKey: ["staff"] });
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Action failed", "error"),
  });

  return (
    <div>
      <div className="banner banner-info">
        <span>Simulated Care-Coordination Workflow: no real patients are contacted. All transitions are validated server-side and logged to the SHA-256 audit trail.</span>
      </div>

      <div className="panel" style={{ marginBottom: 12, display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
        <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
          {STATUS_TABS.map((st) => (
            <button
              key={st || "all"}
              type="button"
              className={`btn btn-sm ${statusFilter === st ? "btn-primary" : ""}`}
              onClick={() => setStatusFilter(st)}
            >
              {st || "All"}
            </button>
          ))}
        </div>
        <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
          <input className="input" placeholder="Action note / reason..." value={note} onChange={(e) => setNote(e.target.value)} style={{ width: 180 }} />
          <select className="select" value={assignStaff} onChange={(e) => setAssignStaff(e.target.value)} aria-label="Default staff slot">
            <option value="Nurse-1">Nurse-1</option>
            <option value="Nurse-2">Nurse-2</option>
            <option value="Pharmacist-1">Pharmacist-1</option>
          </select>
        </div>
      </div>

      {ivQ.isLoading && <div className="panel">Loading care workflow queue...</div>}
      {ivQ.data && (
        <div className="table-wrap">
          <table className="clinical">
            <thead>
              <tr>
                <th>Encounter</th>
                <th>Category (Rule)</th>
                <th>Role</th>
                <th>Assigned</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {ivQ.data.items.map((iv) => (
                <tr key={iv.recommendation_id}>
                  <td className="mono">{iv.encounter_id}</td>
                  <td>
                    <div><strong>{iv.category}</strong></div>
                    <div style={{ fontSize: 11, color: "var(--text-muted)" }}>{iv.rule_id} · {iv.is_primary ? "Primary" : "Secondary"}</div>
                  </td>
                  <td>{iv.responsible_role}</td>
                  <td className="mono">{iv.assigned_staff || "—"}</td>
                  <td>
                    <span className={`badge ${iv.status === "deferred" ? "badge-warn" : iv.status === "completed" ? "badge-ok" : "badge-teal"}`}>
                      {iv.status}
                    </span>
                  </td>
                  <td>
                    <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
                      {hasPermission("intervention:approve") && iv.status === "pending_review" && (
                        <button type="button" className="btn btn-sm btn-primary" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "approve" })}>
                          Approve
                        </button>
                      )}
                      {hasPermission("staff:assign") && iv.status === "approved" && (
                        <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "assign", staff: iv.responsible_role === "pharmacist" ? "Pharmacist-1" : assignStaff })}>
                          Assign
                        </button>
                      )}
                      {hasPermission("workflow:write") && (iv.status === "assigned" || iv.status === "reassigned") && (
                        <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "contact_attempted" })}>
                          Sim Contact
                        </button>
                      )}
                      {hasPermission("workflow:write") && iv.status === "contact_attempted" && (
                        <button type="button" className="btn btn-sm btn-primary" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "complete" })}>
                          Complete
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
