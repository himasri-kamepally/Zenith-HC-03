import React, { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X, AlertTriangle, CheckCircle2, Info, ChevronDown } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { DivergingShapChart } from "./LumeraCharts";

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
  const safetyWarnings = ex?.safety_warnings || d?.safety?.warnings || [];
  const missingList = ex?.explanations?.missing_or_uncertain_information || [];
  const observedFacts = ex?.explanations?.observed_patient_facts || [];
  const obs = d?.source_observations || {};
  const cleaned = d?.cleaned_values || {};
  const calRisk = ex?.calibrated_risk_score ?? d?.model_predictions?.calibrated_risk_score ?? 0;
  const rawRisk = ex?.raw_risk_score ?? d?.model_predictions?.raw_risk_score ?? 0;
  const stayDays =
    d?.admit_date && d?.discharge_date
      ? Math.max(1, Math.round((new Date(d.discharge_date).getTime() - new Date(d.admit_date).getTime()) / 86_400_000))
      : null;

  return (
    <div className="drawer-backdrop" role="dialog" aria-modal="true" aria-label="Patient Care Summary">
      <div className="drawer">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid var(--hairline)", paddingBottom: 12 }}>
          <div>
            <div className="mono" style={{ fontSize: 12, color: "var(--accent)", fontWeight: 700 }}>
              {encounterId} · Patient {d?.patient_id || "..."}
            </div>
            <h2 className="font-editorial" style={{ margin: "2px 0 0", fontSize: 28, fontWeight: 400 }}>
              Patient Care Summary
            </h2>
          </div>
          <button type="button" className="btn btn-sm" onClick={onClose} aria-label="Close patient panel">
            <X size={15} /> Close
          </button>
        </div>

        {detailQ.isLoading || expQ.isLoading ? (
          <div className="panel">Loading patient story...</div>
        ) : !d || !ex ? (
          <div className="banner banner-danger">Unable to load patient details.</div>
        ) : (
          <>
            {/* Featured Hero Score Card (glass-accent) */}
            <section className="glass-accent rounded-[16px] p-4 flex items-center justify-between gap-4 flex-wrap">
              <div>
                <div style={{ fontSize: 12, fontWeight: 600, color: "#526575" }}>Frozen Discharge CatBoost Prediction</div>
                <div className="num" style={{ fontSize: 32, fontWeight: 700, color: calRisk >= 0.2 ? "#C96A52" : "#287C78", lineHeight: 1.1, marginTop: 2 }}>
                  {(calRisk * 100).toFixed(1)}%
                </div>
                <div style={{ fontSize: 12, color: "#526575", marginTop: 4 }}>
                  30-day unplanned risk · Raw model score {(rawRisk * 100).toFixed(1)}%
                </div>
                <div style={{ fontSize: 11, color: "#526575", marginTop: 2 }}>
                  Pathway: <span className="mono">{d.source_pathway || "official_test_dataset"}</span>
                  {d.prediction_timestamp ? ` · Scored ${String(d.prediction_timestamp).slice(0, 16)}` : ""}
                </div>
              </div>
              <div className="glass-subtle rounded-[12px] px-3.5 py-2.5 text-[12px]">
                <div><strong>Dx:</strong> <span className="mono">{cleaned.primary_dx_norm || obs.primary_dx_code_raw || "—"}</span></div>
                <div><strong>Prior Admits (6m/12m):</strong> <span className="num">{cleaned.prior_admissions_6m ?? 0}/{cleaned.prior_admissions_12m ?? 0}</span></div>
                <div><strong>Meds:</strong> <span className="num">{cleaned.n_discharge_medications ?? "—"}</span> · <strong>Stay:</strong> <span className="num">{stayDays ?? "—"}d</span></div>
              </div>
            </section>

            {/* 8-Step Patient Care Journey Stepper */}
            {Array.isArray(d.care_journey_steps) && d.care_journey_steps.length > 0 && (
              <section className="panel" style={{ padding: "12px 14px" }}>
                <div style={{ fontSize: 12.5, fontWeight: 600, marginBottom: 8 }}>Complete Patient Care Journey</div>
                <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(125px, 1fr))", gap: 6 }}>
                  {d.care_journey_steps.map((st: any, idx: number) => (
                    <div
                      key={st.key}
                      className="glass-subtle"
                      style={{
                        padding: "6px 8px",
                        borderRadius: 8,
                        borderLeft: `3px solid ${st.completed ? "#287C78" : "#CBD5E1"}`,
                        fontSize: 11.5,
                      }}
                    >
                      <div style={{ fontWeight: 600, color: st.completed ? "#18324A" : "#64748B" }}>
                        {idx + 1}. {st.label}
                      </div>
                      <div style={{ fontSize: 10.5, color: "#526575", marginTop: 2 }}>{st.detail}</div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Clinical Safety Banner */}
            {safetyWarnings.length > 0 && (
              <div className="banner banner-danger" role="alert" style={{ marginBottom: 0 }}>
                <AlertTriangle size={17} style={{ flexShrink: 0, marginTop: 2 }} />
                <div>
                  <strong>Clinical Safety Review Required</strong>
                  <ul style={{ margin: "4px 0 0 16px", padding: 0, fontSize: 12.5 }}>
                    {safetyWarnings.map((w: any, i: number) => (
                      <li key={i}>{w.message}</li>
                    ))}
                  </ul>
                  <div style={{ fontSize: 11.5, marginTop: 4 }}>
                    Readmission risk does not measure emergency severity; standard clinical judgment takes precedence.
                  </div>
                </div>
              </div>
            )}

            {/* Question 1: What do we know? */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <h3 className="panel-title" style={{ marginBottom: 8 }}>1. What do we know about this patient?</h3>
              <div className="grid-2" style={{ gap: 8, fontSize: 13 }}>
                <div className="glass-subtle rounded-[10px] p-2.5"><strong>Age / Sex:</strong> {obs.age ?? "—"} yrs · {obs.sex ?? "—"}</div>
                <div className="glass-subtle rounded-[10px] p-2.5"><strong>Payer:</strong> {obs.payer_type ?? "—"}</div>
                <div className="glass-subtle rounded-[10px] p-2.5"><strong>Stay Dates:</strong> {d.admit_date} to {d.discharge_date}</div>
                <div className="glass-subtle rounded-[10px] p-2.5"><strong>Follow-up:</strong> {cleaned.followup_scheduled_clean || obs.followup_scheduled_raw || "Not recorded"}</div>
              </div>
              {observedFacts.length > 0 && (
                <ul style={{ margin: "10px 0 0 18px", padding: 0, fontSize: 12.5, color: "var(--ink-secondary)" }}>
                  {observedFacts.slice(0, 4).map((f: string, i: number) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              )}
            </section>

            {/* Question 2: Why prioritized? Diverging Horizontal SHAP Recharts */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, marginBottom: 6 }}>
                <h3 className="panel-title">2. Why has this patient been prioritized?</h3>
                <span className="badge badge-teal">TreeSHAP Log-Odds</span>
              </div>
              <p style={{ margin: "0 0 8px", fontSize: 12.5, color: "var(--ink-secondary)" }}>
                Statistical log-odds contributors in the model (protective left in teal, risk-increasing right in terracotta — never medical proof of causality):
              </p>
              <DivergingShapChart riskIncreasing={posContribs} protective={negContribs} />
            </section>

            {/* Question 3: Missing / uncertain info */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <h3 className="panel-title" style={{ marginBottom: 6 }}>3. What information is missing or uncertain?</h3>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 6 }}>
                <span className="badge badge-neutral">
                  Duplicate check: {d.inferred_attributes?.duplicate_confidence || "NONE"}
                </span>
                {Number(ex?.harmonization_delta || 0) !== 0 && (
                  <span className="badge badge-teal">Duplicate risk harmonized across stays</span>
                )}
              </div>
              {missingList.length === 0 ? (
                <div style={{ fontSize: 12.5, color: "var(--ok)", display: "flex", alignItems: "center", gap: 6 }}>
                  <CheckCircle2 size={14} /> No critical missing labs or data-quality flags detected.
                </div>
              ) : (
                <ul style={{ margin: "4px 0 0 18px", padding: 0, fontSize: 12.5, color: "var(--warn)" }}>
                  {missingList.map((m: string, i: number) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              )}
            </section>

            {/* Question 4: Care team actions */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <h3 className="panel-title" style={{ marginBottom: 8 }}>4. What should the care team consider doing next?</h3>
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {(d.persisted_interventions || d.interventions || []).map((inv: any) => (
                  <div key={inv.recommendation_id} className="glass-subtle" style={{ borderRadius: 12, padding: 12 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                      <strong>{inv.category}</strong>
                      <div style={{ display: "flex", gap: 6 }}>
                        <span className="badge badge-teal">{inv.is_primary ? "Primary Action" : "Secondary"}</span>
                        <span className="badge badge-neutral">Role: {inv.responsible_role}</span>
                      </div>
                    </div>
                    <p style={{ margin: "6px 0", fontSize: 12.5, color: "var(--ink-secondary)" }}>{inv.reason}</p>
                    <div style={{ fontSize: 11.5, color: "var(--ink-muted)", marginBottom: 8 }}>
                      Clinician review required · Simulated prototype action
                    </div>

                    <div style={{ display: "flex", gap: 6, flexWrap: "wrap", alignItems: "center" }}>
                      {hasPermission("intervention:approve") && (
                        <button type="button" className="btn btn-primary btn-sm" onClick={() => actMut.mutate({ recId: inv.recommendation_id, action: "approve" })}>
                          <CheckCircle2 size={13} /> Approve
                        </button>
                      )}
                      {hasPermission("staff:assign") && (
                        <>
                          <select className="select" style={{ padding: "4px 8px", fontSize: 12 }} value={assignSlot} onChange={(e) => setAssignSlot(e.target.value)} aria-label="Staff member">
                            <option value="Nurse-1">Nurse-1</option>
                            <option value="Nurse-2">Nurse-2</option>
                            <option value="Pharmacist-1">Pharmacist-1</option>
                          </select>
                          <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: inv.recommendation_id, action: "assign", staff: assignSlot })}>
                            Assign
                          </button>
                        </>
                      )}
                      {hasPermission("workflow:write") && (
                        <>
                          <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: inv.recommendation_id, action: "contact_attempted" })}>
                            Log Contact Attempt
                          </button>
                          <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: inv.recommendation_id, action: "complete" })}>
                            Mark Completed
                          </button>
                          <button type="button" className="btn btn-sm" onClick={() => actMut.mutate({ recId: inv.recommendation_id, action: "escalate", reason: "Clinician safety review" })}>
                            Escalate
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
              <input
                className="input"
                style={{ width: "100%", marginTop: 10 }}
                placeholder="Optional care team note (saved to simulated audit log)..."
                value={actionNote}
                onChange={(e) => setActionNote(e.target.value)}
              />
            </section>

            {/* Wearable & Check-In Snapshot (when enrolled) */}
            {d.wearable_summary && (
              <section className="panel" style={{ padding: "14px 16px" }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, marginBottom: 6 }}>
                  <h3 className="panel-title">5. Post-Discharge Recovery &amp; Wearable Check-Ins</h3>
                  <span className="badge badge-teal">{d.wearable_summary.enrollment?.status || "active"}</span>
                </div>
                <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>
                  Connected devices: <strong>{d.wearable_summary.devices?.length ?? 0}</strong> ·{" "}
                  Last sync: <span className="mono">{d.wearable_summary.last_sync?.completed_at || "None"}</span> ·{" "}
                  Coverage: <strong>{d.wearable_summary.analytics_summary?.coverage?.coverage_pct ?? 0}%</strong>
                </div>
                {d.wearable_summary.recent_checkins?.length > 0 && (
                  <div className="glass-subtle rounded-[10px] p-2.5" style={{ marginTop: 8, fontSize: 12.5 }}>
                    Latest patient check-in: Feeling <strong>{d.wearable_summary.recent_checkins[0].feeling_score}/5</strong> ·{" "}
                    Callback requested: <strong>{d.wearable_summary.recent_checkins[0].callback_requested ? "YES" : "No"}</strong>
                  </div>
                )}
              </section>
            )}

            {/* Activity & Audit History */}
            {Array.isArray(d.activity_history) && d.activity_history.length > 0 && (
              <section className="panel" style={{ padding: "12px 16px" }}>
                <h3 className="panel-title" style={{ marginBottom: 6 }}>Activity &amp; Intervention Audit Trail</h3>
                <div style={{ display: "flex", flexDirection: "column", gap: 6, fontSize: 12 }}>
                  {d.activity_history.slice(0, 6).map((a: any) => (
                    <div key={a.seq} className="glass-subtle rounded-[8px] px-3 py-1.5" style={{ display: "flex", justifyContent: "space-between", gap: 8, flexWrap: "wrap" }}>
                      <span><strong>{a.action}</strong> by {a.actor} ({a.actor_role}) — {a.reason}</span>
                      <span className="mono" style={{ color: "var(--ink-muted)" }}>{String(a.timestamp_utc).slice(0, 19)}</span>
                    </div>
                  ))}
                </div>
              </section>
            )}

            {/* Expandable Technical Details */}
            <details className="panel" style={{ padding: "12px 16px" }}>
              <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
                <ChevronDown size={14} /> Technical Details (Model Probabilities, TreeSHAP Log-Odds &amp; Rules)
              </summary>
              <div style={{ marginTop: 10, fontSize: 12, color: "var(--ink-secondary)", display: "flex", flexDirection: "column", gap: 6 }}>
                <div>
                  <strong>Model:</strong> <span className="mono">{ex.model_version}</span> ·{" "}
                  <strong>Calibrated Risk:</strong> <span className="mono">{(calRisk * 100).toFixed(2)}%</span> ·{" "}
                  <strong>Raw Model Score:</strong> <span className="mono">{(rawRisk * 100).toFixed(2)}%</span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <Info size={13} /> {ex.explanation_method_and_limitations}
                </div>
              </div>
            </details>
          </>
        )}
      </div>
    </div>
  );
};
