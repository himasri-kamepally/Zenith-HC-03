import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CheckCircle2, Play, QrCode, RefreshCw, ShieldAlert, Watch } from "lucide-react";
import { apiRequest } from "../api/client";
import type { PatientListItem } from "../api/types";
import { PatientCarePanel } from "../components/PatientCarePanel";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

interface Props {
  selectedWeek: string;
}

export const RecoveryMonitoringPage: React.FC<Props> = ({ selectedWeek }) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const [subTab, setSubTab] = useState<"enrolled" | "queue" | "enroll" | "hardware">("enrolled");
  const [selectedEnrId, setSelectedEnrId] = useState<string | null>(null);
  const [selectedEncForCode, setSelectedEncForCode] = useState<string>("");
  const [generatedCode, setGeneratedCode] = useState<any | null>(null);
  const [reviewNote, setReviewNote] = useState<string>("Reviewed wearable trend and discharge context");

  const overviewQ = useQuery({
    queryKey: ["wearables-overview", selectedWeek],
    queryFn: () => apiRequest<any>(`/api/v1/wearables/overview`),
  });

  const queueQ = useQuery({
    queryKey: ["wearables-queue", selectedWeek],
    queryFn: () => apiRequest<any>(`/api/v1/wearables/priority-queue?week=${encodeURIComponent(selectedWeek)}`),
    enabled: Boolean(selectedWeek),
  });

  const patientsQ = useQuery({
    queryKey: ["patients-for-enroll", selectedWeek],
    queryFn: () =>
      apiRequest<{ items: PatientListItem[] }>(
        `/api/v1/patients?week=${encodeURIComponent(selectedWeek)}&page=1&page_size=25`
      ),
    enabled: Boolean(selectedWeek),
  });

  const diagQ = useQuery({
    queryKey: ["wearables-hardware-diagnostics"],
    queryFn: () => apiRequest<any>("/api/v1/wearables/diagnostics"),
    refetchInterval: subTab === "hardware" ? 10_000 : false,
  });

  const enrolledList: any[] = overviewQ.data?.enrolled_patients ?? [];
  const activePatient = useMemo(() => {
    if (!enrolledList.length) return null;
    return enrolledList.find((p) => p.enrollment.enrollment_id === selectedEnrId) || enrolledList[0];
  }, [enrolledList, selectedEnrId]);

  const genCodeMut = useMutation({
    mutationFn: (encounter_id: string) =>
      apiRequest<any>("/api/v1/wearables/enrollments/generate-code", {
        method: "POST",
        body: JSON.stringify({ encounter_id, ttl_minutes: 120 }),
      }),
    onSuccess: (data) => {
      setGeneratedCode(data);
      qc.invalidateQueries({ queryKey: ["wearables-overview"] });
      pushToast(`Generated enrollment code ${data.enrollment_code}`, "ok");
    },
    onError: (e: Error) => pushToast(e.message, "error"),
  });

  const scenarioMut = useMutation({
    mutationFn: ({ enrollment_id, scenario_name }: { enrollment_id: string; scenario_name: string }) =>
      apiRequest<any>("/api/v1/wearables/scenarios/load", {
        method: "POST",
        body: JSON.stringify({ enrollment_id, scenario_name, days: 7, replace_existing_synthetic: true }),
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["wearables-overview"] });
      qc.invalidateQueries({ queryKey: ["wearables-queue"] });
      qc.invalidateQueries({ queryKey: ["agent-activity"] });
      pushToast(`Loaded synthetic scenario (${res.scenario_name}) & triggered agent orchestration`, "ok");
    },
    onError: (e: Error) => pushToast(e.message, "error"),
  });

  const reviewMut = useMutation({
    mutationFn: ({
      proposal_id,
      decision,
      apply_to_worklist = false,
    }: {
      proposal_id: string;
      decision: "approved" | "rejected" | "deferred";
      apply_to_worklist?: boolean;
    }) =>
      apiRequest<any>(`/api/v1/wearables/proposals/${encodeURIComponent(proposal_id)}/review`, {
        method: "POST",
        body: JSON.stringify({ decision, note: reviewNote, apply_to_worklist }),
      }),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["wearables-overview"] });
      qc.invalidateQueries({ queryKey: ["wearables-queue"] });
      qc.invalidateQueries({ queryKey: ["agent-activity"] });
      qc.invalidateQueries({ queryKey: ["worklists"] });
      qc.invalidateQueries({ queryKey: ["interventions"] });
      pushToast(
        res.applied_to_worklist_id
          ? `Proposal ${res.proposal_id} approved & synced to ${res.applied_to_worklist_id}`
          : `Proposal ${res.proposal_id} marked ${res.status}`,
        "ok"
      );
    },
    onError: (e: Error) => pushToast(e.message, "error"),
  });

  const pendingProposalsCount = enrolledList.reduce(
    (acc, item) => acc + (item.proposals?.filter((p: any) => p.status === "pending_review").length ?? 0),
    0
  );

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* KPI strip */}
      <div className="grid-kpi">
        <div className="kpi-card">
          <div className="kpi-label">Enrolled patients</div>
          <div className="kpi-value">{enrolledList.length}</div>
          <div className="kpi-sub">Active post-discharge monitoring</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Pending agent proposals</div>
          <div className="kpi-value">{pendingProposalsCount}</div>
          <div className="kpi-sub">Require human approval</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Weekly outreach limit</div>
          <div className="kpi-value">{queueQ.data?.fairness_allocation_audit?.weekly_capacity ?? 50}</div>
          <div className="kpi-sub">Official CatBoost ranking preserved</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Policy mode</div>
          <div className="kpi-value" style={{ fontSize: 16, marginTop: 10 }}>Demonstration v1.0</div>
          <div className="kpi-sub">Unvalidated operational indicators</div>
        </div>
      </div>

      {/* Sub-navigation */}
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div className="segmented" role="tablist">
          <button type="button" className={`segmented-btn ${subTab === "enrolled" ? "active" : ""}`} onClick={() => setSubTab("enrolled")}>
            <Watch size={14} /> Enrolled patients ({enrolledList.length})
          </button>
          <button type="button" className={`segmented-btn ${subTab === "queue" ? "active" : ""}`} onClick={() => setSubTab("queue")}>
            <Activity size={14} /> Recovery priority queue
          </button>
          <button type="button" className={`segmented-btn ${subTab === "enroll" ? "active" : ""}`} onClick={() => setSubTab("enroll")}>
            <QrCode size={14} /> Generate enrollment code
          </button>
          <button type="button" className={`segmented-btn ${subTab === "hardware" ? "active" : ""}`} onClick={() => setSubTab("hardware")}>
            <Watch size={14} /> Live Hardware Monitor ({diagQ.data?.device_count ?? 0})
          </button>
        </div>
        <button type="button" className="btn btn-sm" onClick={() => { overviewQ.refetch(); queueQ.refetch(); diagQ.refetch(); }}>
          <RefreshCw size={13} /> Refresh &amp; Check Sync
        </button>
      </div>

      {/* Policy Disclaimer */}
      <div className="panel" style={{ background: "var(--warn-bg)", borderColor: "rgba(138, 68, 8, 0.22)", padding: "12px 16px" }}>
        <div style={{ fontSize: 12.5, color: "var(--warn)", fontWeight: 500 }}>
          {overviewQ.data?.policy_disclaimer ||
            "DEMONSTRATION POLICY ONLY: Wearable signals never alter the frozen discharge CatBoost probability."}
        </div>
      </div>

      {subTab === "enroll" && (
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">Generate Time-Limited Patient Enrollment Code</h3>
              <div className="panel-sub">Select a synthetic discharge encounter to link with the Android Patient App.</div>
            </div>
          </div>
          <div style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "center" }}>
            <select
              className="select mono"
              value={selectedEncForCode || patientsQ.data?.items?.[0]?.encounter_id || ""}
              onChange={(e) => setSelectedEncForCode(e.target.value)}
            >
              {(patientsQ.data?.items ?? []).map((p) => (
                <option key={p.encounter_id} value={p.encounter_id}>
                  {p.encounter_id} · {p.entity_patient_id} · {p.department} · Risk {(p.calibrated_risk_score * 100).toFixed(1)}%
                </option>
              ))}
            </select>
            {hasPermission("workflow:write") && (
              <button
                type="button"
                className="btn btn-primary"
                disabled={genCodeMut.isPending}
                onClick={() => {
                  const target = selectedEncForCode || patientsQ.data?.items?.[0]?.encounter_id;
                  if (target) genCodeMut.mutate(target);
                }}
              >
                <QrCode size={14} /> {genCodeMut.isPending ? "Generating..." : "Generate Enrollment Code"}
              </button>
            )}
          </div>

          {generatedCode && (
            <div style={{ marginTop: 16, padding: 16, background: "var(--paper-subtle)", borderRadius: 10, border: "1px solid var(--hairline)" }}>
              <div style={{ fontSize: 12.5, color: "var(--ink-secondary)" }}>Enter this code in the Android HC-03 Patient App (Privacy tab):</div>
              <div className="mono" style={{ fontSize: 24, fontWeight: 700, color: "var(--accent)", margin: "6px 0" }}>
                {generatedCode.enrollment_code}
              </div>
              <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>
                Encounter: <span className="mono">{generatedCode.encounter_id}</span> · Patient Entity:{" "}
                <span className="mono">{generatedCode.entity_patient_id}</span> · Expires: {generatedCode.expires_at}
              </div>
              <div className="mono" style={{ fontSize: 11, marginTop: 8, color: "var(--ink-secondary)", wordBreak: "break-all" }}>
                QR Payload: {generatedCode.qr_payload}
              </div>
            </div>
          )}
        </div>
      )}

      {subTab === "enrolled" && (
        <div className="grid-asym-top">
          {/* Left: Enrolled patients & structured clinical view */}
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {enrolledList.length === 0 ? (
              <div className="panel">
                <h3 className="panel-title">No enrolled patients yet</h3>
                <p className="panel-sub">Use "Generate enrollment code" above to link a synthetic discharge encounter to the Android app.</p>
              </div>
            ) : (
              <>
                <div className="panel" style={{ padding: "12px 16px" }}>
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                    {enrolledList.map((item) => {
                      const id = item.enrollment.enrollment_id;
                      const active = activePatient?.enrollment.enrollment_id === id;
                      return (
                        <button
                          key={id}
                          type="button"
                          className={`btn btn-sm ${active ? "btn-primary" : ""}`}
                          onClick={() => setSelectedEnrId(id)}
                        >
                          <span className="mono">{item.enrollment.encounter_id}</span> · {(item.frozen_discharge_risk * 100).toFixed(1)}%
                        </button>
                      );
                    })}
                  </div>
                </div>

                {activePatient && (
                  <div className="panel" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                    <div className="panel-header" style={{ marginBottom: 0 }}>
                      <div>
                        <h3 className="panel-title">
                          Patient {activePatient.enrollment.entity_patient_id} ({activePatient.enrollment.encounter_id})
                        </h3>
                        <div className="panel-sub">
                          {activePatient.department} · {activePatient.primary_dx_norm} · Status:{" "}
                          <strong>{activePatient.enrollment.status}</strong>
                        </div>
                      </div>
                      <div style={{ textAlign: "right" }}>
                        <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>Frozen Discharge CatBoost Risk</div>
                        <div className="mono" style={{ fontSize: 22, fontWeight: 700, color: "var(--accent)" }}>
                          {(activePatient.frozen_discharge_risk * 100).toFixed(2)}%
                        </div>
                        <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                          {activePatient.frozen_model_version} (unchanged)
                        </div>
                      </div>
                    </div>

                    {/* Synthetic scenario controls for demonstration */}
                    {hasPermission("workflow:write") && (
                      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", padding: 10, background: "var(--paper-subtle)", borderRadius: 8 }}>
                        <span style={{ fontSize: 12.5, color: "var(--ink-secondary)", alignSelf: "center", marginRight: 4 }}>
                          Synthetic 7-day scenario:
                        </span>
                        <button
                          type="button"
                          className="btn btn-sm"
                          disabled={scenarioMut.isPending}
                          onClick={() =>
                            scenarioMut.mutate({
                              enrollment_id: activePatient.enrollment.enrollment_id,
                              scenario_name: "cardiorespiratory_drift",
                            })
                          }
                        >
                          <Play size={12} /> Cardiorespiratory Drift
                        </button>
                        <button
                          type="button"
                          className="btn btn-sm"
                          disabled={scenarioMut.isPending}
                          onClick={() =>
                            scenarioMut.mutate({
                              enrollment_id: activePatient.enrollment.enrollment_id,
                              scenario_name: "stable_recovery",
                            })
                          }
                        >
                          <Play size={12} /> Stable Recovery
                        </button>
                      </div>
                    )}

                    {/* 1. What has changed since discharge */}
                    <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 12 }}>
                      <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 4 }}>What has changed since discharge</div>
                      <div style={{ fontSize: 13.5, color: "var(--ink-primary)" }}>{activePatient.analytics.change_summary}</div>
                      <div style={{ display: "flex", gap: 16, flexWrap: "wrap", marginTop: 8, fontSize: 12.5, color: "var(--ink-secondary)" }}>
                        <span>Provenance: <strong>{activePatient.analytics.provenances_present.join(", ") || "none"}</strong></span>
                        <span>Coverage: <strong>{activePatient.analytics.coverage.coverage_pct}%</strong> ({activePatient.analytics.coverage.valid_records} valid records)</span>
                        <span>Recent Steps Avg: <strong>{activePatient.analytics.recent.steps_daily ?? "—"}</strong></span>
                        <span>Recent SpO2 Min: <strong>{activePatient.analytics.recent.spo2_min_pct ?? "—"}%</strong></span>
                        <span>Quiet HR Avg: <strong>{activePatient.analytics.recent.resting_hr_bpm ?? "—"} bpm</strong></span>
                      </div>
                    </div>

                    {/* 2. Supporting evidence & Signals */}
                    <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 12 }}>
                      <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 6 }}>Available supporting evidence</div>
                      {(activePatient.analytics.review_signals ?? []).length === 0 ? (
                        <div style={{ fontSize: 13, color: "var(--ok)" }}>No adverse demonstration signals triggered.</div>
                      ) : (
                        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                          {activePatient.analytics.review_signals.map((sig: any) => (
                            <div
                              key={sig.signal_id}
                              style={{
                                padding: "8px 10px",
                                borderRadius: 8,
                                background: sig.severity === "high" ? "var(--danger-bg)" : "var(--warn-bg)",
                                fontSize: 12.5,
                              }}
                            >
                              <strong>{sig.title}</strong> ({sig.severity}): {sig.evidence}
                            </div>
                          ))}
                        </div>
                      )}
                      {activePatient.recent_checkins?.length > 0 && (
                        <div style={{ marginTop: 8, fontSize: 12.5, color: "var(--ink-secondary)" }}>
                          Latest check-in: Feeling <strong>{activePatient.recent_checkins[0].feeling_score}/5</strong> ·{" "}
                          Callback requested: <strong>{activePatient.recent_checkins[0].callback_requested ? "YES" : "No"}</strong>{" "}
                          {activePatient.recent_checkins[0].callback_reason ? `(${activePatient.recent_checkins[0].callback_reason})` : ""}
                        </div>
                      )}
                    </div>

                    <PatientCarePanel key={activePatient.enrollment.enrollment_id} enrollmentId={activePatient.enrollment.enrollment_id} />
                    {/* 3. Missing / Requires verification */}
                    <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 12 }}>
                      <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 4 }}>Information requiring verification</div>
                      <ul style={{ margin: 0, paddingLeft: 18, fontSize: 12.5, color: "var(--ink-secondary)" }}>
                        {(activePatient.analytics.missing_information ?? []).map((m: string, idx: number) => (
                          <li key={idx}>{m}</li>
                        ))}
                      </ul>
                    </div>

                    {/* 4. Recovery timeline table */}
                    {(activePatient.analytics.daily_series ?? []).length > 0 && (
                      <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 12, overflowX: "auto" }}>
                        <div style={{ fontWeight: 600, fontSize: 13.5, marginBottom: 6 }}>Daily recovery timeline</div>
                        <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12.5 }}>
                          <thead>
                            <tr style={{ textAlign: "left", color: "var(--ink-muted)", borderBottom: "1px solid var(--hairline)" }}>
                              <th style={{ padding: "4px 6px" }}>Date</th>
                              <th style={{ padding: "4px 6px" }}>Steps</th>
                              <th style={{ padding: "4px 6px" }}>Quiet HR</th>
                              <th style={{ padding: "4px 6px" }}>Mixed HR</th>
                              <th style={{ padding: "4px 6px" }}>SpO2 Min</th>
                              <th style={{ padding: "4px 6px" }}>Sleep Est (min)</th>
                            </tr>
                          </thead>
                          <tbody>
                            {activePatient.analytics.daily_series.map((d: any) => (
                              <tr key={d.date} style={{ borderBottom: "1px solid var(--hairline)" }}>
                                <td className="mono" style={{ padding: "4px 6px" }}>{d.date}</td>
                                <td className="mono" style={{ padding: "4px 6px" }}>{d.steps_observed ? d.steps_total : "Missing"}</td>
                                <td className="mono" style={{ padding: "4px 6px" }}>{d.resting_hr_mean ?? "—"}</td>
                                <td className="mono" style={{ padding: "4px 6px" }}>{d.ambulatory_hr_mean ?? "—"}</td>
                                <td className="mono" style={{ padding: "4px 6px" }}>{d.spo2_min ?? "—"}</td>
                                <td className="mono" style={{ padding: "4px 6px" }}>{d.sleep_est_min ?? "—"}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </div>

          {/* Right: Connected Devices + Proposed Care Actions + Clinician Reports */}
          <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            {activePatient && (
              <>
                <div className="panel">
                  <h3 className="panel-title">Connected Devices & Sync</h3>
                  {activePatient.devices.length === 0 ? (
                    <div className="panel-sub">No device registered yet for this enrollment.</div>
                  ) : (
                    activePatient.devices.map((d: any) => (
                      <div key={d.device_id} style={{ marginTop: 10, padding: 10, borderRadius: 8, background: "var(--paper-subtle)", fontSize: 12.5 }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 6 }}>
                          <span style={{ fontWeight: 600 }}>{d.device_name}</span>
                          {activePatient.data_freshness && (
                            <span className={`badge ${activePatient.data_freshness.status === "fresh" || activePatient.data_freshness.status === "recent" ? "badge-ok" : "badge-warn"}`}>
                              {activePatient.data_freshness.label}
                            </span>
                          )}
                        </div>
                        <div className="mono" style={{ color: "var(--ink-secondary)", marginTop: 3 }}>
                          {d.adapter_type} · provenance={d.provenance} · state={d.connection_state}
                        </div>
                        <div style={{ color: "var(--ink-muted)", marginTop: 2 }}>
                          Battery: {d.last_battery_pct ?? "—"}% · Last sync: {d.last_sync_at || "Never"}
                        </div>
                      </div>
                    ))
                  )}
                  {(activePatient.sync_logs ?? []).length > 0 && (
                    <div style={{ marginTop: 10, fontSize: 11.5, color: "var(--ink-secondary)" }}>
                      <strong>Latest Syncs:</strong>{" "}
                      {activePatient.sync_logs.slice(0, 3).map((s: any) => (
                        <div key={s.sync_id} className="mono" style={{ marginTop: 2 }}>
                          {String(s.completed_at).slice(0, 19)} · +{s.records_inserted} new / {s.records_deduplicated} dedup ({s.source_adapter})
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="panel">
                  <h3 className="panel-title">Suggested Next Action & Staff Approval</h3>
                  {(activePatient.proposals ?? []).length === 0 ? (
                    <div className="panel-sub">No agent proposals generated yet.</div>
                  ) : (
                    activePatient.proposals.map((p: any) => (
                      <div key={p.proposal_id} style={{ marginTop: 10, padding: 12, borderRadius: 8, border: "1px solid var(--hairline)" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", fontSize: 12 }}>
                          <span className="mono" style={{ fontWeight: 600 }}>{p.proposal_type}</span>
                          <span style={{ fontWeight: 600, color: p.status === "approved" ? "var(--ok)" : "var(--warn)" }}>{p.status}</span>
                        </div>
                        <div style={{ fontSize: 13, marginTop: 6 }}>{p.recommended_action}</div>
                        <div style={{ fontSize: 12, color: "var(--ink-secondary)", marginTop: 4 }}>
                          Responsible role: <strong>{p.recommended_role}</strong> · Indicator: <strong>{p.priority_indicator} pts</strong>{" "}
                          <span style={{ color: "var(--ink-muted)" }}>({p.priority_label})</span>
                        </div>
                        {p.status === "pending_review" && hasPermission("intervention:approve") && (
                          <div style={{ marginTop: 10, display: "flex", flexDirection: "column", gap: 8 }}>
                            <input
                              className="input"
                              value={reviewNote}
                              onChange={(e) => setReviewNote(e.target.value)}
                              placeholder="Review note..."
                            />
                            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                              <button
                                type="button"
                                className="btn btn-sm btn-primary"
                                onClick={() =>
                                  reviewMut.mutate({ proposal_id: p.proposal_id, decision: "approved", apply_to_worklist: true })
                                }
                              >
                                <CheckCircle2 size={13} /> Approve & Sync Call List
                              </button>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() =>
                                  reviewMut.mutate({ proposal_id: p.proposal_id, decision: "approved", apply_to_worklist: false })
                                }
                              >
                                Approve Only
                              </button>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => reviewMut.mutate({ proposal_id: p.proposal_id, decision: "deferred" })}
                              >
                                Defer
                              </button>
                              <button
                                type="button"
                                className="btn btn-sm"
                                onClick={() => reviewMut.mutate({ proposal_id: p.proposal_id, decision: "rejected" })}
                              >
                                Reject
                              </button>
                            </div>
                          </div>
                        )}
                      </div>
                    ))
                  )}
                </div>

                {activePatient.reports?.length > 0 && (
                  <div className="panel">
                    <h3 className="panel-title">Latest Grounded Clinician Report</h3>
                    <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 4 }}>
                      {activePatient.reports[0].experimental_notice} · {activePatient.reports[0].period_start} to {activePatient.reports[0].period_end}
                    </div>
                    <div style={{ fontSize: 13, marginTop: 8 }}>{activePatient.reports[0].observed_changes}</div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {subTab === "queue" && (
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">Recovery-Aware Operational Review Queue ({selectedWeek})</h3>
              <div className="panel-sub">
                Separate from the frozen Official CatBoost encounter ranking. Preserves standard care for non-wearable patients.
              </div>
            </div>
          </div>

          {queueQ.data?.fairness_allocation_audit && (
            <div style={{ padding: 12, background: "var(--paper-subtle)", borderRadius: 8, marginBottom: 14, fontSize: 12.5 }}>
              <strong>Wearable Allocation Fairness Audit:</strong> Wearable enrolled top-50 rate:{" "}
              <span className="mono">{(queueQ.data.fairness_allocation_audit.wearable_top_rate * 100).toFixed(1)}%</span> · Non-wearable top-50 rate:{" "}
              <span className="mono">{(queueQ.data.fairness_allocation_audit.non_wearable_top_rate * 100).toFixed(1)}%</span> ·{" "}
              {queueQ.data.fairness_allocation_audit.standard_care_guarantee}
            </div>
          )}

          <div style={{ overflowX: "auto" }}>
            <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
              <thead>
                <tr style={{ textAlign: "left", color: "var(--ink-muted)", borderBottom: "1px solid var(--hairline)" }}>
                  <th style={{ padding: "6px 8px" }}>Queue Rank</th>
                  <th style={{ padding: "6px 8px" }}>Patient Entity</th>
                  <th style={{ padding: "6px 8px" }}>Official Rank</th>
                  <th style={{ padding: "6px 8px" }}>Frozen Discharge Risk</th>
                  <th style={{ padding: "6px 8px" }}>Wearable</th>
                  <th style={{ padding: "6px 8px" }}>Operational Indicator (Unvalidated)</th>
                  <th style={{ padding: "6px 8px" }}>Latest Proposal</th>
                </tr>
              </thead>
              <tbody>
                {(queueQ.data?.items ?? []).slice(0, 30).map((it: any) => (
                  <tr key={it.entity_patient_id} style={{ borderBottom: "1px solid var(--hairline)" }}>
                    <td className="mono" style={{ padding: "6px 8px" }}>{it.recovery_queue_rank ?? "Waitlist"}</td>
                    <td className="mono" style={{ padding: "6px 8px" }}>{it.entity_patient_id}</td>
                    <td className="mono" style={{ padding: "6px 8px" }}>#{it.official_rank_in_week}</td>
                    <td className="mono" style={{ padding: "6px 8px" }}>{(it.frozen_discharge_risk * 100).toFixed(2)}%</td>
                    <td style={{ padding: "6px 8px" }}>{it.wearable_enrolled ? "Enrolled" : "Standard care"}</td>
                    <td className="mono" style={{ padding: "6px 8px", fontWeight: 600 }}>{it.operational_priority_indicator} pts</td>
                    <td style={{ padding: "6px 8px", fontSize: 12 }}>
                      {it.latest_proposal ? `${it.latest_proposal.proposal_type} (${it.latest_proposal.status})` : "Baseline discharge plan"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
      {subTab === "hardware" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="panel" style={{ background: "var(--teal-50)", borderColor: "var(--teal-100)", padding: "12px 16px" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
              <div style={{ fontSize: 12.5 }}>
                <strong>Local Hardware Demonstration Mode (Isolated):</strong>{" "}
                {diagQ.data?.isolation_notice ||
                  "Physical smartwatch telemetry (`provenance=hardware_test`) is verified live and never mixed with synthetic patient scores."}
              </div>
              <button type="button" className="btn btn-primary btn-sm" onClick={() => diagQ.refetch()} disabled={diagQ.isFetching}>
                <RefreshCw size={13} /> {diagQ.isFetching ? "Checking Sync..." : "Manual Sync Refresh"}
              </button>
            </div>
          </div>

          {(diagQ.data?.devices ?? []).length === 0 ? (
            <div className="panel">
              <h3 className="panel-title">No physical smartwatch records synced yet</h3>
              <p className="panel-sub" style={{ marginTop: 6 }}>
                Connect the Fire-Boltt FB BSW052 in the Android Patient App (Diagnostic / Hardware Test mode) and tap <strong>Sync Now</strong> to observe genuine BLE measurements, timestamps, battery status, and sync logs here.
              </p>
            </div>
          ) : (
            (diagQ.data?.devices ?? []).map((item: any) => {
              const dev = item.device;
              return (
                <div key={dev.device_id} className="panel" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                  <div className="panel-header" style={{ marginBottom: 0 }}>
                    <div>
                      <h3 className="panel-title">{dev.device_name}</h3>
                      <div className="mono" style={{ fontSize: 12, color: "var(--ink-secondary)" }}>
                        {dev.adapter_type} · Firmware: {dev.firmware_version || "Unknown"} · Provenance: {dev.provenance}
                      </div>
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                      <span className={`badge ${dev.connection_state === "connected" ? "badge-ok" : "badge-neutral"}`}>
                        {dev.connection_state}
                      </span>
                      <span className="badge badge-neutral mono">Battery: {dev.last_battery_pct ?? "—"}%</span>
                      <span className={`badge ${item.freshness?.status === "fresh" ? "badge-ok" : "badge-warn"}`}>
                        {item.freshness?.label}
                      </span>
                    </div>
                  </div>

                  {/* Verified vs Unverified Capabilities */}
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", fontSize: 12 }}>
                    <span style={{ color: "var(--ink-secondary)", fontWeight: 600 }}>Verified Capabilities:</span>
                    {(dev.capabilities ?? []).map((c: string) => (
                      <span key={c} className="badge badge-ok">{c}</span>
                    ))}
                    {(dev.unverified_capabilities ?? []).length > 0 && (
                      <>
                        <span style={{ color: "var(--ink-muted)", fontWeight: 600, marginLeft: 8 }}>Unverified (Not Claimed):</span>
                        {dev.unverified_capabilities.map((u: string) => (
                          <span key={u} className="badge badge-neutral">{u}</span>
                        ))}
                      </>
                    )}
                  </div>

                  <div style={{ display: "flex", gap: 14, flexWrap: "wrap", fontSize: 12.5, color: "var(--ink-secondary)" }}>
                    <span>Last sync: <strong className="mono">{dev.last_sync_at || "Never"}</strong></span>
                    <span>New in latest sync: <strong className="num">{item.new_records_count}</strong></span>
                    <span>Earlier historical records: <strong className="num">{item.historical_records_count}</strong></span>
                  </div>

                  {/* Sensor Tables */}
                  <div className="grid-2">
                    <div style={{ overflowX: "auto" }}>
                      <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>Latest Heart-Rate Measurements</div>
                      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
                        <thead>
                          <tr style={{ textAlign: "left", color: "var(--ink-muted)", borderBottom: "1px solid var(--hairline)" }}>
                            <th style={{ padding: "4px 6px" }}>Measured At</th>
                            <th style={{ padding: "4px 6px" }}>Value</th>
                            <th style={{ padding: "4px 6px" }}>Sync Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(item.latest_heart_rate ?? []).slice(0, 10).map((m: any) => (
                            <tr key={m.measurement_id} style={{ borderBottom: "1px solid var(--hairline)" }}>
                              <td className="mono" style={{ padding: "4px 6px" }}>{String(m.measured_at).slice(0, 19)}</td>
                              <td className="mono" style={{ padding: "4px 6px" }}>{m.value_num} {m.unit}</td>
                              <td style={{ padding: "4px 6px" }}>
                                <span className={`badge ${m.is_new_in_latest_sync ? "badge-teal" : "badge-neutral"}`}>
                                  {m.is_new_in_latest_sync ? "New in Sync" : "Historical"}
                                </span>
                              </td>
                            </tr>
                          ))}
                          {(item.latest_heart_rate ?? []).length === 0 && (
                            <tr><td colSpan={3} style={{ padding: 6, color: "var(--ink-muted)" }}>No HR history synced yet.</td></tr>
                          )}
                        </tbody>
                      </table>
                    </div>

                    <div style={{ overflowX: "auto" }}>
                      <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>Latest SpO2 &amp; Steps</div>
                      <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 12 }}>
                        <thead>
                          <tr style={{ textAlign: "left", color: "var(--ink-muted)", borderBottom: "1px solid var(--hairline)" }}>
                            <th style={{ padding: "4px 6px" }}>Type &amp; Time</th>
                            <th style={{ padding: "4px 6px" }}>Reading</th>
                            <th style={{ padding: "4px 6px" }}>Sync Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {[...(item.latest_spo2 ?? []).slice(0, 5), ...(item.latest_steps ?? []).slice(0, 5)].map((m: any) => (
                            <tr key={m.measurement_id} style={{ borderBottom: "1px solid var(--hairline)" }}>
                              <td className="mono" style={{ padding: "4px 6px" }}>{m.measurement_type} · {String(m.measured_at).slice(0, 19)}</td>
                              <td className="mono" style={{ padding: "4px 6px" }}>{m.value_num} {m.unit}</td>
                              <td style={{ padding: "4px 6px" }}>
                                <span className={`badge ${m.is_new_in_latest_sync ? "badge-teal" : "badge-neutral"}`}>
                                  {m.is_new_in_latest_sync ? "New in Sync" : "Historical"}
                                </span>
                              </td>
                            </tr>
                          ))}
                          {(item.latest_spo2 ?? []).length === 0 && (item.latest_steps ?? []).length === 0 && (
                            <tr><td colSpan={3} style={{ padding: 6, color: "var(--ink-muted)" }}>No SpO2 or steps synced yet.</td></tr>
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>

                  {/* Sync Activity Log */}
                  {(item.sync_logs ?? []).length > 0 && (
                    <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: 10 }}>
                      <div style={{ fontWeight: 600, fontSize: 13, marginBottom: 6 }}>Synchronization Activity Log</div>
                      <div style={{ display: "flex", flexDirection: "column", gap: 4, fontSize: 12 }}>
                        {item.sync_logs.slice(0, 6).map((s: any) => (
                          <div key={s.sync_id} className="glass-subtle rounded-[8px] px-3 py-1.5" style={{ display: "flex", justifyContent: "space-between", flexWrap: "wrap" }}>
                            <span className="mono">{String(s.completed_at).slice(0, 19)} · {s.source_adapter} · {s.status}</span>
                            <span>Received: <strong>{s.records_received}</strong> · Newly inserted: <strong>{s.records_inserted}</strong> · Deduplicated: <strong>{s.records_deduplicated}</strong></span>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      )}
    </div>
  );
};
