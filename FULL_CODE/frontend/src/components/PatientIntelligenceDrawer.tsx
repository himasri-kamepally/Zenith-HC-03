import React, { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { X, AlertTriangle, CheckCircle2, Info, ChevronDown } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { AnatomyFocusViewer } from "./AnatomyFocusViewer";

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
  const [arrivalStatus, setArrivalStatus] = useState("expected_followup");
  const [reportingStatus, setReportingStatus] = useState("manual_checkin");
  const [symptomTraj, setSymptomTraj] = useState("stable");
  const [obsReadmit, setObsReadmit] = useState<string>("");
  const [surgComp, setSurgComp] = useState(false);
  const [outcomeNote, setOutcomeNote] = useState("");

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

  const outcomeMut = useMutation({
    mutationFn: () =>
      apiRequest(`/api/v1/outcomes/${encodeURIComponent(encounterId!)}`, {
        method: "POST",
        body: JSON.stringify({
          arrival_status: arrivalStatus,
          reporting_status: reportingStatus,
          symptom_trajectory: symptomTraj,
          surgical_complication_flag: surgComp,
          observed_readmitted_30d: obsReadmit === "" ? null : Number(obsReadmit),
          clinical_notes: outcomeNote,
        }),
      }),
    onSuccess: () => {
      pushToast("Post-discharge +1 outcome recorded for follow-up & shadow retraining.", "ok");
      qc.invalidateQueries({ queryKey: ["patient-detail", encounterId] });
      qc.invalidateQueries({ queryKey: ["patient-exp", encounterId] });
      qc.invalidateQueries({ queryKey: ["cohort-pulse"] });
      qc.invalidateQueries({ queryKey: ["shadow-status"] });
    },
    onError: (err) => {
      pushToast(err instanceof ApiError ? err.detail : "Outcome save failed", "error");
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
  const clinCat = ex?.explanations?.clinical_risk_category || d?.inferred_attributes?.clinical_risk_category;
  const aiNotes = ex?.explanations?.ai_clinical_notes;
  const aiSynth = ex?.explanations?.ai_synthesis;
  const existingOutcome = d?.post_discharge_outcome;

  return createPortal(
    <div
      className="modal-center-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Patient Care Summary"
      onClick={onClose}
    >
      <div className="modal-center" onClick={(e) => e.stopPropagation()}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", borderBottom: "1px solid var(--border)", paddingBottom: 12 }}>
          <div>
            <div className="mono" style={{ fontSize: 12, color: "var(--teal-700)", fontWeight: 700 }}>
              {encounterId} · Patient {d?.patient_id || "..."}
            </div>
            <h2 style={{ margin: "2px 0 0", fontSize: 18 }}>Patient Care Summary</h2>
          </div>
          <button type="button" className="btn btn-sm" onClick={onClose} aria-label="Close patient panel">
            <X size={15} /> Close
          </button>
        </div>

        {detailQ.isLoading || expQ.isLoading ? (
          <div>Loading patient story...</div>
        ) : !d || !ex ? (
          <div className="banner banner-danger">Unable to load patient details.</div>
        ) : (
          <>
            {/* Clinical Safety Banner (Always Visible) */}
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

            {/* Question 1: What do we know about this patient? */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <h3 className="panel-title" style={{ marginBottom: 8 }}>1. What do we know about this patient?</h3>
              <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, fontSize: 13 }}>
                <div><strong>Age / Sex:</strong> {obs.age ?? "—"} yrs · {obs.sex ?? "—"}</div>
                <div><strong>Payer:</strong> {obs.payer_type ?? "—"}</div>
                <div><strong>Stay Dates:</strong> {d.admit_date} to {d.discharge_date}</div>
                <div><strong>Primary Dx:</strong> <span className="mono">{cleaned.primary_dx_norm || obs.primary_dx_code_raw || "—"}</span></div>
                <div><strong>Follow-up:</strong> {cleaned.followup_scheduled_clean || obs.followup_scheduled_raw || "Not recorded"}</div>
                <div><strong>Duplicate Status:</strong> {d.inferred_attributes?.duplicate_confidence || "NONE"}</div>
              </div>
              {observedFacts.length > 0 && (
                <ul style={{ margin: "10px 0 0 18px", padding: 0, fontSize: 12.5, color: "var(--text-secondary)" }}>
                  {observedFacts.slice(0, 4).map((f: string, i: number) => (
                    <li key={i}>{f}</li>
                  ))}
                </ul>
              )}
            </section>

            <AnatomyFocusViewer
              dxCode={cleaned.primary_dx_norm || obs.primary_dx_code_raw}
              department={obs.department}
              procedures={obs.procedures}
              categoryCode={clinCat?.category_code}
              categoryLabel={clinCat?.category_label}
              riskScore={Number(calRisk || 0)}
              compact
            />

            {/* Question 2: Why has this patient been prioritized? */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, marginBottom: 8, flexWrap: "wrap" }}>
                <h3 className="panel-title">2. Why this risk was assigned (AI &amp; Surgical Analysis)</h3>
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {clinCat && (
                    <span
                      className={`badge ${
                        clinCat.category_code === "SURGICAL_OPERATION"
                          ? "badge-danger"
                          : clinCat.category_code === "ACUTE_COMPLEX_MEDICAL"
                          ? "badge-warn"
                          : "badge-ok"
                      }`}
                    >
                      {clinCat.category_label}
                    </span>
                  )}
                  <span className="badge badge-teal mono" style={{ fontSize: 13 }}>
                    {(calRisk * 100).toFixed(1)}% 30-day risk
                  </span>
                </div>
              </div>

              {clinCat?.category_reason && (
                <div className="glass-subtle" style={{ padding: "8px 12px", fontSize: 12.5, marginBottom: 10 }}>
                  <strong>Clinical Discrimination:</strong> {clinCat.category_reason}
                </div>
              )}

              {aiSynth && (
                <div className="glass-accent" style={{ padding: "10px 12px", marginBottom: 10, fontSize: 12.5 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6, gap: 8 }}>
                    <strong>AI Clinical Synthesis</strong>
                    <span className="badge badge-neutral mono" style={{ fontSize: 10 }}>
                      {aiSynth.analysis_source === "groq_llm_grounded" ? `Groq · ${aiSynth.model}` : "Deterministic SHAP"}
                    </span>
                  </div>
                  <div style={{ marginBottom: 4 }}>{aiSynth.why_high_risk}</div>
                  {aiSynth.recommended_watchpoints && (
                    <div style={{ color: "var(--ink-secondary)" }}>
                      <strong>Watchpoints:</strong> {aiSynth.recommended_watchpoints}
                    </div>
                  )}
                </div>
              )}

              {aiNotes && (
                <div style={{ marginBottom: 10, fontSize: 12.5 }}>
                  <div style={{ fontWeight: 600, marginBottom: 4 }}>AI Points — Why Risk Occurred &amp; Pipeline Steps</div>
                  <ul style={{ margin: "0 0 6px 18px", padding: 0, color: "var(--ink-secondary)" }}>
                    {(aiNotes.risk_factor_points || []).map((pt: string, i: number) => (
                      <li key={i}>{pt}</li>
                    ))}
                  </ul>
                  <details style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                    <summary style={{ cursor: "pointer", fontWeight: 600 }}>How the ML pipeline processed this encounter (5 steps + bias guardrail)</summary>
                    <ul style={{ margin: "6px 0 0 18px", padding: 0 }}>
                      {(aiNotes.processing_pipeline_points || []).map((step: string, i: number) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ul>
                    <div style={{ marginTop: 4 }}>{aiNotes.demographic_bias_guardrail}</div>
                  </details>
                </div>
              )}

              <p style={{ margin: "0 0 10px", fontSize: 12.5, color: "var(--text-secondary)" }}>
                Top statistical risk contributors from CatBoost TreeSHAP (statistical association, not medical proof of cause):
              </p>

              <div className="grid-2" style={{ gap: 12 }}>
                <div>
                  <div style={{ fontSize: 12, fontWeight: 700, color: "var(--danger-700)", marginBottom: 5 }}>
                    Factors Increasing Risk
                  </div>
                  {posContribs.slice(0, 4).map((c: any) => (
                    <div key={c.feature} style={{ fontSize: 12.5, marginBottom: 6 }}>
                      <div style={{ fontWeight: 500 }}>{c.readable}</div>
                      <div style={{ height: 5, background: "#f1f5f9", borderRadius: 3, marginTop: 2 }}>
                        <div style={{ width: `${(Math.abs(c.shap_log_odds_raw_model) / maxShap) * 100}%`, height: "100%", background: "var(--danger-700)", borderRadius: 3 }} />
                      </div>
                    </div>
                  ))}
                </div>
                <div>
                  <div style={{ fontSize: 12, fontWeight: 700, color: "var(--ok-700)", marginBottom: 5 }}>
                    Protective Factors
                  </div>
                  {negContribs.slice(0, 4).map((c: any) => (
                    <div key={c.feature} style={{ fontSize: 12.5, marginBottom: 6 }}>
                      <div style={{ fontWeight: 500 }}>{c.readable}</div>
                      <div style={{ height: 5, background: "#f1f5f9", borderRadius: 3, marginTop: 2 }}>
                        <div style={{ width: `${(Math.abs(c.shap_log_odds_raw_model) / maxShap) * 100}%`, height: "100%", background: "var(--ok-700)", borderRadius: 3 }} />
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </section>

            {/* Question 3: What information is missing or uncertain? */}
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
                <div style={{ fontSize: 12.5, color: "var(--ok-700)", display: "flex", alignItems: "center", gap: 6 }}>
                  <CheckCircle2 size={14} /> No critical missing labs or data-quality flags detected.
                </div>
              ) : (
                <ul style={{ margin: "4px 0 0 18px", padding: 0, fontSize: 12.5, color: "var(--warn-700)" }}>
                  {missingList.map((m: string, i: number) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
              )}
            </section>

            {/* Question 4: What should the care team consider doing next? */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <h3 className="panel-title" style={{ marginBottom: 8 }}>4. What should the care team consider doing next?</h3>
              <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                {(d.persisted_interventions || d.interventions || []).map((inv: any) => (
                  <div key={inv.recommendation_id} style={{ border: "1px solid var(--border)", borderRadius: "var(--radius-sm)", padding: 12, background: "var(--bg-subtle)" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
                      <strong>{inv.category}</strong>
                      <div style={{ display: "flex", gap: 6 }}>
                        <span className="badge badge-teal">{inv.is_primary ? "Primary Action" : "Secondary"}</span>
                        <span className="badge badge-neutral">Role: {inv.responsible_role}</span>
                      </div>
                    </div>
                    <p style={{ margin: "6px 0", fontSize: 12.5, color: "var(--text-secondary)" }}>{inv.reason}</p>
                    <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginBottom: 8 }}>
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

            {/* Post-Prediction +1 Outcome & Worsening Symptom Tracking */}
            <section className="panel" style={{ padding: "14px 16px" }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 8, gap: 8 }}>
                <h3 className="panel-title">5. Post-Prediction Tracking &amp; +1 Outcome Feedback</h3>
                {existingOutcome && (
                  <span className={`badge ${existingOutcome.symptom_trajectory === "worsening" ? "badge-danger" : "badge-teal"}`}>
                    {existingOutcome.symptom_trajectory} · {existingOutcome.arrival_status}
                  </span>
                )}
              </div>
              {hasPermission("workflow:write") ? (
                <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, fontSize: 12.5 }}>
                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span>Who is coming (Arrival Status)</span>
                    <select className="select" value={arrivalStatus} onChange={(e) => setArrivalStatus(e.target.value)}>
                      <option value="expected_followup">Expected Follow-up</option>
                      <option value="arrived_clinic">Arrived at Clinic</option>
                      <option value="readmitted_unplanned">Unplanned Readmission (+1)</option>
                      <option value="completed_home">Completed Safely at Home (0)</option>
                    </select>
                  </label>
                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span>Who is reporting</span>
                    <select className="select" value={reportingStatus} onChange={(e) => setReportingStatus(e.target.value)}>
                      <option value="reporting_active">Active Wearable Reporting</option>
                      <option value="manual_checkin">Manual Nurse / Phone Check-in</option>
                      <option value="silent_nonreporting">Non-Reporting (Silent)</option>
                    </select>
                  </label>
                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span>Symptom Trajectory</span>
                    <select className="select" value={symptomTraj} onChange={(e) => setSymptomTraj(e.target.value)}>
                      <option value="improving">Improving</option>
                      <option value="stable">Stable</option>
                      <option value="worsening">Worsening Symptoms</option>
                    </select>
                  </label>
                  <label style={{ display: "flex", flexDirection: "column", gap: 4 }}>
                    <span>+1 Training Label (Next Dataset)</span>
                    <select className="select" value={obsReadmit} onChange={(e) => setObsReadmit(e.target.value)}>
                      <option value="">Still under observation</option>
                      <option value="1">1 — Readmitted within 30d (+1)</option>
                      <option value="0">0 — No 30d readmission (0)</option>
                    </select>
                  </label>
                  <label style={{ gridColumn: "1 / -1", display: "flex", alignItems: "center", gap: 8 }}>
                    <input type="checkbox" checked={surgComp} onChange={(e) => setSurgComp(e.target.checked)} />
                    <span>Surgical wound / post-operative complication observed</span>
                  </label>
                  <input
                    className="input"
                    style={{ gridColumn: "1 / -1" }}
                    placeholder="Follow-up or worsening symptom note..."
                    value={outcomeNote}
                    onChange={(e) => setOutcomeNote(e.target.value)}
                  />
                  <div style={{ gridColumn: "1 / -1" }}>
                    <button type="button" className="btn btn-primary btn-sm" disabled={outcomeMut.isPending} onClick={() => outcomeMut.mutate()}>
                      {outcomeMut.isPending ? "Saving..." : "Save Post-Prediction Status & +1 Label"}
                    </button>
                  </div>
                </div>
              ) : (
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                  {existingOutcome ? `Notes: ${existingOutcome.clinical_notes || "Recorded"}` : "No post-prediction outcome recorded yet."}
                </div>
              )}
            </section>

            {/* Expandable Technical Details */}
            <details className="panel" style={{ padding: "12px 16px" }}>
              <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
                <ChevronDown size={14} /> Technical Details (Model Probabilities, TreeSHAP Log-Odds &amp; Rules)
              </summary>
              <div style={{ marginTop: 10, fontSize: 12, color: "var(--text-secondary)", display: "flex", flexDirection: "column", gap: 6 }}>
                <div>
                  <strong>Model:</strong> <span className="mono">{ex.model_version}</span> ·{" "}
                  <strong>Calibrated Risk:</strong> <span className="mono">{(calRisk * 100).toFixed(2)}%</span> ·{" "}
                  <strong>Raw Model Score:</strong> <span className="mono">{(rawRisk * 100).toFixed(2)}%</span>
                </div>
                <div>
                  <strong>Top TreeSHAP (raw log-odds):</strong>{" "}
                  <span className="mono">
                    {posContribs.slice(0, 3).map((c: any) => `${c.feature}: +${Number(c.shap_log_odds_raw_model).toFixed(3)}`).join(", ")}
                  </span>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 5 }}>
                  <Info size={13} /> {ex.explanation_method_and_limitations}
                </div>
              </div>
            </details>
          </>
        )}
      </div>
    </div>,
    document.body
  );
};
