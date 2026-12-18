import React from "react";
import { useQuery } from "@tanstack/react-query";
import { Bot, RefreshCw } from "lucide-react";
import { apiRequest } from "../api/client";

export const AgentActivityPage: React.FC = () => {
  const activityQ = useQuery({
    queryKey: ["agent-activity"],
    queryFn: () => apiRequest<any>("/api/v1/wearables/agent/activity?limit=50"),
  });

  const tasks: any[] = activityQ.data?.tasks ?? [];
  const decisions: any[] = activityQ.data?.review_decisions ?? [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <h3 className="panel-title">Care Coordination Agent Execution Log</h3>
          <div className="panel-sub">
            Displays persisted orchestration tasks, actual typed tool calls, human approval gates, and replanning events.
            Offline deterministic rule-based planner active (no invented LLM reasoning).
          </div>
        </div>
        <button type="button" className="btn btn-sm" onClick={() => activityQ.refetch()}>
          <RefreshCw size={13} /> Refresh
        </button>
      </div>

      {tasks.length === 0 ? (
        <div className="panel">
          <div className="panel-sub">No agent tasks executed yet. Enroll a patient or load a synthetic recovery scenario in Recovery Monitoring.</div>
        </div>
      ) : (
        tasks.map((t) => (
          <div key={t.task_id} className="panel" style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 8 }}>
              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                <Bot size={16} />
                <span className="mono" style={{ fontWeight: 600 }}>{t.task_id}</span>
                <span style={{ color: "var(--ink-secondary)", fontSize: 13 }}>
                  Patient <span className="mono">{t.entity_patient_id}</span> · Mode: <strong>{t.planner_mode}</strong>
                </span>
              </div>
              <span
                style={{
                  fontSize: 12,
                  fontWeight: 600,
                  padding: "3px 8px",
                  borderRadius: 6,
                  background: t.status === "replanned" ? "var(--warn-bg)" : t.status === "completed" ? "var(--ok-bg)" : "var(--accent-soft)",
                  color: t.status === "replanned" ? "var(--warn)" : t.status === "completed" ? "var(--ok)" : "var(--accent)",
                }}
              >
                {t.status} (attempts: {t.attempt_count})
              </span>
            </div>

            <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
              {t.plan?.planner_note} · Trigger: <span className="mono">{t.plan?.trigger_reason}</span> · Proposal:{" "}
              <span className="mono">{t.plan?.proposal_type}</span> ({t.plan?.recommended_role})
            </div>

            <div style={{ background: "var(--paper-subtle)", borderRadius: 8, padding: 10 }}>
              <div style={{ fontSize: 12, fontWeight: 600, marginBottom: 6, color: "var(--ink-secondary)" }}>
                Recorded Specialist Tool Calls ({t.tool_history?.length ?? 0})
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                {(t.tool_history ?? []).map((call: any, idx: number) => (
                  <div key={idx} className="mono" style={{ fontSize: 11.5, display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                    <span>
                      {idx + 1}. {call.tool} [{call.status}]
                    </span>
                    <span style={{ color: "var(--ink-muted)" }}>
                      {call.output_summary || call.reason || ""}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          </div>
        ))
      )}

      {decisions.length > 0 && (
        <div className="panel">
          <h3 className="panel-title">Human Approval Decisions</h3>
          <div style={{ marginTop: 8, display: "flex", flexDirection: "column", gap: 6 }}>
            {decisions.map((d) => (
              <div key={d.decision_id} style={{ fontSize: 12.5, borderBottom: "1px solid var(--hairline)", paddingBottom: 6 }}>
                <span className="mono">{d.proposal_id}</span> → <strong>{d.decision}</strong> by {d.actor} ({d.actor_role}) · {d.note}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
