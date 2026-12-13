import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X, AlertTriangle, CheckCircle2 } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

interface DrawerProps {
  encounterId: string | null;
  onClose: () => void;
}

export const PatientIntelligenceDrawer: React.FC<DrawerProps> = ({ encounterId, onClose }) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();
  const [actionNote, setActionNote] = useState("");
  const [assignSlot, setAssignSlot] = useState("Nurse-1");

  const detailQ = useQuery({
    queryKey: ["patient-detail", encounterId],
    queryFn: () => apiRequest<any>(`/api/v1/patients/${encodeURIComponent(encounterId!)}`),
    enabled: Boolean(encounterId),
  });

  const expQ = useQuery({
    queryKey: ["patient-exp", encounterId],
    queryFn: () => apiRequest<any>(`/api/v1/patients/${encodeURIComponent(encounterId!)}/explanation`),
    enabled: Boolean(encounterId),
  });

  const actMut = useMutation({
    mutationFn: ({ recId, action, staff, reason }: { recId: string; action: string; staff?: string; reason?: string }) =>
      apiRequest(`/api/v1/interventions/${encodeURIComponent(recId)}/action`, {
        method: "POST",
        body: JSON.stringify({ action, assigned_staff: staff, reason, note: actionNote }),
      }),
    onSuccess: () => {
      pushToast("Intervention workflow updated.", "ok");
      setActionNote("");
      qc.invalidateQueries({ queryKey: ["patient-detail", encounterId] });
      qc.invalidateQueries({ queryKey: ["interventions"] });
      qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
    onError: (err) => {
      pushToast(err instanceof ApiError ? err.detail : "Action failed", "error");
    },
  });

  if (!encounterId) return null;

  const d = detailQ.data;
  const ex = expQ.data;
  const posContribs = ex?.explanations?.model_associated_risk_contributors?.risk_increasing || [];
  const negContribs = ex?.explanations?.model_associated_risk_contributors?.protective || [];
  const maxShap = Math.max(0.01, ...posContribs.map((c: any) => Math.abs(c.shap_log_odds_raw_model)), ...negContribs.map((c: any) => Math.abs(c.shap_log_odds_raw_model)));

  return (
    <div className="drawer-backdrop" role="dialog" aria-modal="true" aria-label="Patient Intelligence Panel">
      <div className="drawer">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid var(--border)", paddingBottom: 10 }}>
          <div>
            <div className="mono" style={{ fontSize: 12, color: "var(--teal-700)", fontWeight: 700 }}>{encounterId}</div>
            <h2 style={{ margin: 0, fontSize: 17 }}>Patient Intelligence &amp; Explanation</h2>
          </div>
          <button type="button" className="btn btn-sm" onClick={onClose} aria-label="Close panel">
            <X size={15} /> Close
          </button>
        </div>

        {(detailQ.isLoading || expQ.isLoading) && <div>Loading patient intelligence &amp; TreeSHAP explanations...</div>}
        {detailQ.isError && <div className="banner banner-danger">{(detailQ.error as Error).message}</div>}

        {d && (
          <>
            {/* Safety Warnings */}
            {d.safety?.requires_clinician_escalation && (
              <div className="banner banner-danger">
                <AlertTriangle size={16} />
                <div>
                  <strong>Clinician Escalation Flagged:</strong> {d.safety.escalation_reasons.join("; ")}
                </div>
              </div>
            )}
            {d.safety?.uncertain_duplicate_warning && (
              <div className="banner banner-warn">
                <AlertTriangle size={16} />
                <span>{d.safety.uncertain_duplicate_warning}</span>
              </div>
            )}

            {/* Readmission Risk */}
            <div className="panel" style={{ background: "var(--bg-subtle)" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
                <div>
                  <div className="kpi-label">Calibrated 30-Day Unplanned Risk</div>
                  <div className="kpi-value mono" style={{ color: d.model_predictions.calibrated_risk_score >= 0.2 ? "var(--danger-700)" : "var(--teal-700)" }}>
                    {(d.model_predictions.calibrated_risk_score * 100).toFixed(1)}%
                  </div>
                </div>
                <div style={{ fontSize: 11.5, color: "var(--text-secondary)", textAlign: "right" }}>
                  <div>Raw model score: <span className="mono">{(d.model_predictions.raw_risk_score * 100).toFixed(1)}%</span></div>
                  <div>Duplicate harmonization delta: <span className="mono">{d.model_predictions.harmonization_delta >= 0 ? "+" : ""}{(d.model_predictions.harmonization_delta * 100).toFixed(2)}%</span></div>
                  <div>Model: <span className="mono">{d.model_predictions.model_version}</span></div>
                </div>
              </div>
              <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 6 }}>
                Not an emergency triage score. {d.safety?.safety_disclaimer}
              </div>
            </div>

            {/* Observed Clinical Facts */}
            <div className="panel">
              <h3 className="panel-title" style={{ marginBottom: 6 }}>Observed Patient Facts</h3>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginBottom: 6 }}>
                Patient ID: <span className="mono">{d.patient_id}</span> · Entity: <span className="mono">{d.inferred_attributes?.entity_patient_id}</span> · Age/Sex: {d.source_observations?.age}/{d.source_observations?.sex} · Payer: {d.source_observations?.payer_type}
              </div>
              <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5 }}>
                {(d.explanations?.observed_patient_facts || []).map((f: string, idx: number) => (
                  <li key={idx}>{f}</li>
                ))}
              </ul>
              {d.related_encounters?.length > 0 && (
                <div style={{ marginTop: 8, fontSize: 12 }}>
                  <strong>Related Suspected Duplicate Encounters:</strong>{" "}
                  {d.related_encounters.map((re: any) => `${re.encounter_id} (${re.patient_id}, ${re.duplicate_confidence})`).join(", ")}
                </div>
              )}
            </div>

            {/* TreeSHAP Contributions */}
            {ex && (
              <div className="panel">
                <h3 className="panel-title" style={{ marginBottom: 4 }}>Model-Associated Risk Contributors (Raw Log-Odds)</h3>
                <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 8 }}>
                  {ex.explanations?.model_associated_risk_contributors?.space_note} Not causal proof.
                </div>
                {posContribs.map((c: any) => (
                  <div key={c.feature} style={{ display: "grid", gridTemplateColumns: "1fr 90px 56px", alignItems: "center", gap: 6, fontSize: 12, marginBottom: 4 }}>
                    <span>{c.readable}</span>
                    <div style={{ height: 8, background: "#fee4e2", borderRadius: 2 }}>
                      <div style={{ width: `${Math.round((Math.abs(c.shap_log_odds_raw_model) / maxShap) * 100)}%`, height: "100%", background: "var(--danger-700)" }} />
                    </div>
                    <span className="mono" style={{ textAlign: "right", color: "var(--danger-700)" }}>+{c.shap_log_odds_raw_model.toFixed(3)}</span>
                  </div>
                ))}
                {negContribs.map((c: any) => (
                  <div key={c.feature} style={{ display: "grid", gridTemplateColumns: "1fr 90px 56px", alignItems: "center", gap: 6, fontSize: 12, marginBottom: 4 }}>
                    <span>{c.readable}</span>
                    <div style={{ height: 8, background: "#d1fae5", borderRadius: 2 }}>
                      <div style={{ width: `${Math.round((Math.abs(c.shap_log_odds_raw_model) / maxShap) * 100)}%`, height: "100%", background: "var(--ok-700)" }} />
                    </div>
                    <span className="mono" style={{ textAlign: "right", color: "var(--ok-700)" }}>{c.shap_log_odds_raw_model.toFixed(3)}</span>
                  </div>
                ))}
              </div>
            )}

            {/* Missing Information */}
            {d.explanations?.missing_or_uncertain_information?.length > 0 && (
              <div className="panel">
                <h3 className="panel-title" style={{ marginBottom: 4 }}>Missing or Uncertain Information</h3>
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12, color: "var(--warn-700)" }}>
                  {d.explanations.missing_or_uncertain_information.map((m: string, idx: number) => (
                    <li key={idx}>{m}</li>
                  ))}
                </ul>
              </div>
            )}

            {/* Interventions & Workflow Actions */}
            <div className="panel">
              <h3 className="panel-title" style={{ marginBottom: 8 }}>Clinician-Reviewed Intervention Recommendations</h3>
              <div style={{ display: "flex", gap: 6, marginBottom: 10, flexWrap: "wrap" }}>
                <input
                  className="input"
                  style={{ flex: 1, minWidth: 160 }}
                  placeholder="Optional review/outreach note..."
                  value={actionNote}
                  onChange={(e) => setActionNote(e.target.value)}
                />
                <select className="select" value={assignSlot} onChange={(e) => setAssignSlot(e.target.value)} aria-label="Staff slot">
                  <option value="Nurse-1">Nurse-1</option>
                  <option value="Nurse-2">Nurse-2</option>
                  <option value="Pharmacist-1">Pharmacist-1</option>
                </select>
              </div>
              {(d.persisted_interventions || []).map((iv: any) => (
                <div key={iv.recommendation_id} style={{ border: "1px solid var(--border)", borderRadius: 4, padding: 10, marginBottom: 8 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
                    <strong>{iv.category}</strong>
                    <div style={{ display: "flex", gap: 4 }}>
                      <span className="badge badge-neutral">{iv.rule_id}</span>
                      <span className={`badge ${iv.status === "completed" || iv.status === "approved" ? "badge-ok" : iv.status === "deferred" ? "badge-warn" : "badge-teal"}`}>
                        {iv.status}
                      </span>
                    </div>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>{iv.reason}</div>
                  <div style={{ fontSize: 11, color: "var(--text-muted)", marginTop: 3 }}>
                    Role: {iv.responsible_role} {iv.assigned_staff ? `· Assigned: ${iv.assigned_staff}` : ""} · {iv.evidence_source}
                  </div>
                  {iv.deferred_reason && (
                    <div style={{ fontSize: 11.5, color: "var(--warn-700)", marginTop: 3 }}>Deferred: {iv.deferred_reason}</div>
                  )}
                  <div style={{ display: "flex", gap: 5, marginTop: 8, flexWrap: "wrap" }}>
                    {hasPermission("intervention:approve") && iv.status === "pending_review" && (
                      <button type="button" className="btn btn-sm btn-primary" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "approve" })}>
                        <CheckCircle2 size={12} /> Approve
                      </button>
                    )}
                    {hasPermission("staff:assign") && iv.status === "approved" && (
                      <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "assign", staff: assignSlot })}>
                        Assign {assignSlot}
                      </button>
                    )}
                    {hasPermission("workflow:write") && (iv.status === "assigned" || iv.status === "reassigned") && (
                      <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "contact_attempted" })}>
                        Record Sim Contact
                      </button>
                    )}
                    {hasPermission("workflow:write") && iv.status === "contact_attempted" && (
                      <button type="button" className="btn btn-sm btn-primary" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "complete" })}>
                        Complete Sim
                      </button>
                    )}
                    {hasPermission("workflow:write") && iv.status !== "closed" && iv.status !== "deferred" && (
                      <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: iv.recommendation_id, action: "defer", reason: actionNote || "Deferred pending review" })}>
                        Defer
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </>
        )}
      </div>
    </div>
  );
};
