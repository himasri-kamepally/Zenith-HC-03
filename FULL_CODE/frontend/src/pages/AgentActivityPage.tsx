import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bot, CheckCircle2, RefreshCw, ShieldCheck, XCircle } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

export const AgentActivityPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});

  const activityQ = useQuery({
    queryKey: ["agent-activity"],
    queryFn: () => apiRequest<any>("/api/v1/wearables/agent/activity?limit=50"),
  });

  const staffQ = useQuery({
    queryKey: ["reviewer-staff"],
    queryFn: () => apiRequest<any>("/api/v1/staff"),
  });

  const reviewMut = useMutation({
    mutationFn: ({
      proposalId,
      decision,
      note,
    }: {
      proposalId: string;
      decision: "approve" | "reject";
      note: string;
    }) =>
      apiRequest<any>(`/api/v1/wearables/proposals/${encodeURIComponent(proposalId)}/review`, {
        method: "POST",
        body: JSON.stringify({
          decision,
          note: note || `Clinician ${decision}d proposal`,
          apply_to_worklist: decision === "approve",
        }),
      }),
    onSuccess: (_, vars) => {
      qc.invalidateQueries({ queryKey: ["agent-activity"] });
      qc.invalidateQueries({ queryKey: ["wearables-queue"] });
      pushToast(`Proposal ${vars.proposalId} ${vars.decision}d`, "ok");
    },
    onError: (e: Error) => pushToast(e.message, "error"),
  });

  const tasks: any[] = activityQ.data?.tasks ?? [];
  const decisions: any[] = activityQ.data?.review_decisions ?? [];
  const staffMembers: any[] = staffQ.data?.staff ?? staffQ.data?.items ?? [];
  const canApprove = hasPermission("intervention:approve");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <h2 className="panel-title">Clinical Reviewer &amp; Agentic Care Proposals</h2>
          <p className="panel-sub">
            Review care-coordination proposals, inspect rationale and staff workload, and record human approval or rejection.
          </p>
        </div>
        <button type="button" className="btn btn-sm" onClick={() => activityQ.refetch()}>
          <RefreshCw size={13} /> Refresh
        </button>
      </div>

      <div className="banner banner-warn">
        <AlertTriangle size={16} style={{ flexShrink: 0 }} />
        <span>
          <strong>Clinical Oversight Required:</strong> Proposals are decision-support recommendations only and never execute autonomous medical actions.
        </span>
      </div>

      {/* Staff Availability Summary */}
      {staffMembers.length > 0 && (
        <div className="panel">
          <h3 className="panel-title" style={{ marginBottom: 10 }}>Care Team Availability &amp; Workload</h3>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(190px, 1fr))", gap: 10 }}>
            {staffMembers.map((s: any) => (
              <div key={s.staff_id || s.name} className="glass-subtle" style={{ padding: 12 }}>
                <div style={{ fontSize: 13, fontWeight: 600 }}>{s.display_name || s.name}</div>
                <div className="mono" style={{ fontSize: 10.5, color: "var(--ink-muted)", marginTop: 2 }}>
                  {s.role} · {s.active_load ?? s.assigned_count ?? 0}/{s.weekly_cap ?? s.capacity ?? 20} assigned
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Proposals & Tasks */}
      <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
        {tasks.length === 0 ? (
          <div className="panel">
            <div className="panel-sub">
              No pending agentic proposals yet. Enroll a patient or load a recovery scenario in Recovery Monitoring to generate proposals.
            </div>
          </div>
        ) : (
          tasks.map((t: any) => {
            const proposalId = t.plan?.proposal_id || t.proposal_id || t.task_id;
            const noteVal = reviewNotes[proposalId] ?? "";
            const isDecided = t.status === "approved" || t.status === "rejected" || t.status === "completed";
            return (
              <div key={t.task_id} className="panel" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
                  <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                    <Bot size={16} style={{ color: "var(--moss)" }} />
                    <span className="mono" style={{ fontWeight: 600 }}>{t.task_id}</span>
                    <span style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
                      Patient <span className="mono">{t.entity_patient_id}</span> · Role: <strong>{t.plan?.recommended_role || "care_team"}</strong>
                    </span>
                  </div>
                  <span className="badge badge-neutral mono">{t.status}</span>
                </div>

                <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
                  <strong>Rationale:</strong> {t.plan?.planner_note || t.plan?.trigger_reason || "Triggered by recovery monitoring"}
                </div>

                {canApprove && !isDecided && (
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center", paddingTop: 6 }}>
                    <input
                      className="input"
                      style={{ flex: "1 1 240px" }}
                      placeholder="Reviewer clinical note (optional)"
                      value={noteVal}
                      onChange={(e) => setReviewNotes((prev) => ({ ...prev, [proposalId]: e.target.value }))}
                    />
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      disabled={reviewMut.isPending}
                      onClick={() => reviewMut.mutate({ proposalId, decision: "approve", note: noteVal })}
                    >
                      <CheckCircle2 size={13} /> Approve
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={reviewMut.isPending}
                      onClick={() => reviewMut.mutate({ proposalId, decision: "reject", note: noteVal })}
                    >
                      <XCircle size={13} /> Reject
                    </button>
                  </div>
                )}
              </div>
            );
          })
        )}
      </div>

      {/* Review Decision Audit */}
      {decisions.length > 0 && (
        <div className="panel">
          <h3 className="panel-title" style={{ marginBottom: 10, display: "flex", alignItems: "center", gap: 8 }}>
            <ShieldCheck size={16} style={{ color: "var(--moss)" }} /> Recorded Clinical Review Decisions
          </h3>
          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {decisions.map((d: any, idx: number) => (
              <div key={d.decision_id || idx} className="glass-subtle" style={{ padding: 10, fontSize: 12.5 }}>
                <span className="mono" style={{ fontWeight: 600 }}>{d.proposal_id}</span> ·{" "}
                <strong>{d.decision}</strong> by {d.actor} — {d.note}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
