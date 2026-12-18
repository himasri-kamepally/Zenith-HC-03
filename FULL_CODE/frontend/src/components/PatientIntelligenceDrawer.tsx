import React, { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X, AlertTriangle, CheckCircle2, Info, ChevronDown } from "lucide-react";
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

  useEffect(() => {
    if (!encounterId) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [encounterId, onClose]);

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
      pushToast("Care journey updated (simulated prototype action).", "ok");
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
  const maxShap = Math.max(
    0.01,
    ...posContribs.map((c: any) => Math.abs(c.shap_log_odds_raw_model)),
    ...negContribs.map((c: any) => Math.abs(c.shap_log_odds_raw_model))
  );
  const safetyWarnings = ex?.safety_warnings || d?.safety?.warnings || [];
  const missingList = ex?.explanations?.missing_or_uncertain_information || [];
  const observedFacts = ex?.explanations?.observed_patient_facts || [];
  const obs = d?.source_observations || {};
  const cleaned = d?.cleaned_values || {};
  const calRisk = ex?.calibrated_risk_score ?? d?.model_predictions?.calibrated_risk_score ?? 0;
  const rawRisk = ex?.raw_risk_score ?? d?.model_predictions?.raw_risk_score ?? 0;

  const modalNode = (
    <div
      className="drawer-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Patient Care Summary"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="drawer">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", borderBottom: "1px solid var(--hairline)", paddingBottom: 10 }}>
          <div>
            <div className="mono" style={{ fontSize: 12.5, color: "var(--moss)", fontWeight: 700 }}>
              {encounterId} · Patient {d?.patient_id || "..."}
            </div>
            <h2 style={{ margin: "2px 0 0", fontSize: 21 }}>Patient Care Summary</h2>
          </div>
          <button type="button" className="btn btn-sm" onClick={onClose} aria-label="Close patient panel">
            <X size={15} /> Close
          </button>
        </div>

        {detailQ.isLoading || expQ.isLoading ? (
          <div style={{ padding: "24px 0", textAlign: "center", color: "var(--ink-muted)" }}>Loading patient summary...</div>
        ) : !d || !ex ? (
          <div className="banner banner-danger">Unable to load patient details.</div>
        ) : (
          <>
            {/* Compact Safety Alert if triggered */}
            {safetyWarnings.length > 0 && (
              <div className="banner banner-danger" role="alert" style={{ padding: "8px 12px", fontSize: 12 }}>
                <AlertTriangle size={15} style={{ flexShrink: 0 }} />
                <div>
                  <strong>Clinical Safety Review:</strong> {safetyWarnings.map((w: any) => w.message).join(" · ")}
                </div>
              </div>
            )}

            {/* SECTION 1 — Compact Patient Overview Strip */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <div className="mono" style={{ fontSize: 11.5, fontWeight: 600, color: "var(--ink-muted)", marginBottom: 8 }}>
                1. PATIENT OVERVIEW
              </div>
              <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(170px, 1fr))", gap: "8px 16px", fontSize: 14 }}>
                <div><span style={{ color: "var(--ink-muted)" }}>Patient ID:</span> <strong className="mono">{d.patient_id || "—"}</strong></div>
                <div><span style={{ color: "var(--ink-muted)" }}>Age / Sex:</span> <strong>{obs.age ?? "—"}y · {obs.sex ?? "—"}</strong></div>
                <div><span style={{ color: "var(--ink-muted)" }}>Department:</span> <strong>{obs.department || "—"}</strong></div>
                <div><span style={{ color: "var(--ink-muted)" }}>Discharge:</span> <strong className="mono">{d.discharge_date || "—"}</strong></div>
                <div><span style={{ color: "var(--ink-muted)" }}>Primary Dx:</span> <strong className="mono">{cleaned.primary_dx_norm || obs.primary_dx_code_raw || "—"}</strong></div>
                <div><span style={{ color: "var(--ink-muted)" }}>Length of Stay:</span> <strong>{obs.length_of_stay_days ?? "—"} days</strong></div>
              </div>
            </section>

            {/* SECTION 2 & 3 Side-by-Side for Zero-Scroll Visibility */}
            <div className="grid-2" style={{ gap: 12, alignItems: "stretch" }}>
              {/* SECTION 2 — Risk Assessment */}
              <section className="panel" style={{ padding: "12px 14px", display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 8 }}>
                <div>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 8 }}>
                    <span className="mono" style={{ fontSize: 11.5, fontWeight: 600, color: "var(--ink-muted)" }}>2. RISK ASSESSMENT</span>
                    <div style={{ display: "flex", gap: 6 }}>
                      <span className="badge badge-teal mono" style={{ fontSize: 13.5 }}>
                        {(calRisk * 100).toFixed(1)}%
                      </span>
                      <span className="badge badge-neutral mono" style={{ fontSize: 12 }}>
                        {calRisk >= 0.25 ? "High" : calRisk >= 0.12 ? "Moderate" : "Lower"}
                      </span>
                    </div>
                  </div>

                  <div style={{ fontSize: 13, fontWeight: 700, color: "var(--danger)", marginBottom: 5 }}>
                    Factors Increasing Risk
                  </div>
                  {posContribs.slice(0, 3).map((c: any) => (
                    <div key={c.feature} style={{ fontSize: 13.5, marginBottom: 6 }}>
                      <div style={{ fontWeight: 500, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }} title={c.readable}>
                        {c.readable}
                      </div>
                      <div style={{ height: 5, background: "rgba(45, 53, 54, 0.08)", borderRadius: 3, marginTop: 3 }}>
                        <div style={{ width: `${(Math.abs(c.shap_log_odds_raw_model) / maxShap) * 100}%`, height: "100%", background: "var(--danger)", borderRadius: 3 }} />
                      </div>
                    </div>
                  ))}

                  {negContribs.length > 0 && (
                    <>
                      <div style={{ fontSize: 13, fontWeight: 700, color: "var(--moss)", marginTop: 10, marginBottom: 5 }}>
                        Protective Associations
                      </div>
                      {negContribs.slice(0, 2).map((c: any) => (
                        <div key={c.feature} style={{ fontSize: 13.5, marginBottom: 6 }}>
                          <div style={{ fontWeight: 500, whiteSpace: "nowrap", overflow: "hidden", textOverflow: "ellipsis" }} title={c.readable}>
                            {c.readable}
                          </div>
                          <div style={{ height: 5, background: "rgba(45, 53, 54, 0.08)", borderRadius: 3, marginTop: 3 }}>
                            <div style={{ width: `${(Math.abs(c.shap_log_odds_raw_model) / maxShap) * 100}%`, height: "100%", background: "var(--moss)", borderRadius: 3 }} />
                          </div>
                        </div>
                      ))}
                    </>
                  )}
                </div>

                <div style={{ fontSize: 12.5, color: "var(--ink-muted)", borderTop: "1px solid var(--hairline)", paddingTop: 8 }}>
                  Statistical associations in the model, not proof of causation.
                </div>
              </section>

              {/* SECTION 3 — Care Recommendations */}
              <section className="panel" style={{ padding: "14px 16px", display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 10 }}>
                <div>
                  <div className="mono" style={{ fontSize: 11.5, fontWeight: 600, color: "var(--ink-muted)", marginBottom: 8 }}>
                    3. CARE RECOMMENDATIONS
                  </div>
                  <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                    {(d.persisted_interventions || d.interventions || []).slice(0, 2).map((inv: any) => (
                      <div key={inv.recommendation_id} style={{ border: "1px solid var(--hairline)", borderRadius: 8, padding: "10px 12px", background: "rgba(255,255,255,0.56)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                          <strong style={{ fontSize: 14 }}>{inv.category}</strong>
                          <span className="badge badge-neutral" style={{ fontSize: 11.5 }}>{inv.responsible_role}</span>
                        </div>
                        <p style={{ margin: "5px 0 8px", fontSize: 13, color: "var(--ink-secondary)", lineHeight: 1.45 }}>{inv.reason}</p>

                        <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                          {hasPermission("intervention:approve") && (
                            <button type="button" className="btn btn-primary btn-sm" style={{ padding: "4px 10px", fontSize: 12.5 }} onClick={() => actMut.mutate({ recId: inv.recommendation_id, action: "approve" })}>
                              <CheckCircle2 size={13} /> Approve
                            </button>
                          )}
                          {hasPermission("staff:assign") && (
                            <>
                              <select className="select" style={{ padding: "4px 8px", fontSize: 12.5, height: 30 }} value={assignSlot} onChange={(e) => setAssignSlot(e.target.value)} aria-label="Staff member">
                                <option value="Nurse-1">Nurse-1</option>
                                <option value="Nurse-2">Nurse-2</option>
                                <option value="Pharmacist-1">Pharmacist-1</option>
                              </select>
                              <button type="button" className="btn btn-sm" style={{ padding: "4px 10px", fontSize: 12.5 }} onClick={() => actMut.mutate({ recId: inv.recommendation_id, action: "assign", staff: assignSlot })}>
                                Assign
                              </button>
                            </>
                          )}
                          {hasPermission("workflow:write") && (
                            <button type="button" className="btn btn-sm" style={{ padding: "4px 10px", fontSize: 12.5 }} onClick={() => actMut.mutate({ recId: inv.recommendation_id, action: "complete" })}>
                              Complete
                            </button>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <input
                  className="input"
                  style={{ width: "100%", padding: "7px 10px", fontSize: 13 }}
                  placeholder="Optional care team note..."
                  value={actionNote}
                  onChange={(e) => setActionNote(e.target.value)}
                />
              </section>
            </div>

            {/* Collapsible Additional Information */}
            <details style={{ fontSize: 13, color: "var(--ink-secondary)" }}>
              <summary style={{ cursor: "pointer", fontWeight: 600, display: "inline-flex", alignItems: "center", gap: 5 }}>
                <ChevronDown size={14} /> Additional information (duplicate check, missing labs &amp; model metadata)
              </summary>
              <div className="panel" style={{ marginTop: 8, padding: "10px 12px", display: "flex", flexDirection: "column", gap: 4 }}>
                <div>
                  <strong>Duplicate Status:</strong> {d.inferred_attributes?.duplicate_confidence || "NONE"} ·{" "}
                  <strong>Payer:</strong> {obs.payer_type ?? "—"} ·{" "}
                  <strong>Follow-up:</strong> {cleaned.followup_scheduled_clean || obs.followup_scheduled_raw || "Not recorded"}
                </div>
                {missingList.length > 0 && <div><strong>Missing / Uncertain:</strong> {missingList.join("; ")}</div>}
                <div>
                  <strong>Model:</strong> <span className="mono">{ex.model_version}</span> ·{" "}
                  <strong>Calibrated:</strong> <span className="mono">{(calRisk * 100).toFixed(2)}%</span> ·{" "}
                  <strong>Raw:</strong> <span className="mono">{(rawRisk * 100).toFixed(2)}%</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <Info size={12} /> {ex.explanation_method_and_limitations}
                </div>
              </div>
            </details>
          </>
        )}
      </div>
    </div>
  );

  return typeof document !== "undefined" ? createPortal(modalNode, document.body) : modalNode;
};
