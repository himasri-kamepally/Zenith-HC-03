import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, CheckCircle2, Play, RefreshCw, ShieldAlert, Watch } from "lucide-react";
import { apiRequest } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

export const RecoveryMonitoringPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const [subTab, setSubTab] = useState<"pulse" | "enrolled" | "queue">("pulse");
  const [selectedEnrId, setSelectedEnrId] = useState<string | null>(null);

  const pulseQ = useQuery({
    queryKey: ["cohort-pulse", selectedWeek],
    queryFn: () => apiRequest<any>(`/api/v1/monitoring/cohort-pulse?week=${encodeURIComponent(selectedWeek)}`),
    enabled: Boolean(selectedWeek),
  });

  const overviewQ = useQuery({
    queryKey: ["wearables-overview", selectedWeek],
    queryFn: () => apiRequest<any>("/api/v1/wearables/overview"),
  });

  const queueQ = useQuery({
    queryKey: ["wearables-queue", selectedWeek],
    queryFn: () =>
      apiRequest<any>(`/api/v1/wearables/priority-queue?week=${encodeURIComponent(selectedWeek)}`),
    enabled: Boolean(selectedWeek),
  });

  const enrolledList: any[] = overviewQ.data?.enrolled_patients ?? [];
  const activePatient = useMemo(() => {
    if (!enrolledList.length) return null;
    return enrolledList.find((p) => p.enrollment?.enrollment_id === selectedEnrId) || enrolledList[0];
  }, [enrolledList, selectedEnrId]);

  const scenarioMut = useMutation({
    mutationFn: ({ enrollment_id, scenario_name }: { enrollment_id: string; scenario_name: string }) =>
      apiRequest<any>("/api/v1/wearables/scenarios/load", {
        method: "POST",
        body: JSON.stringify({
          enrollment_id,
          scenario_name,
          days: 7,
          replace_existing_synthetic: true,
        }),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["wearables-overview"] });
      qc.invalidateQueries({ queryKey: ["wearables-queue"] });
      qc.invalidateQueries({ queryKey: ["agent-activity"] });
      pushToast("Synthetic 7-day recovery scenario loaded & evaluated", "ok");
    },
    onError: (e: Error) => pushToast(e.message, "error"),
  });

  const queueItems: any[] = queueQ.data?.items ?? queueQ.data?.queue ?? [];

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      <div className="panel" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
        <div>
          <h2 className="panel-title">Post-Discharge Recovery Monitoring</h2>
          <p className="panel-sub">
            Enrolled patient telemetry, Fire-Boltt FB BSW052 device sync state, and recovery priority queue.
          </p>
        </div>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            type="button"
            className={`btn btn-sm ${subTab === "pulse" ? "btn-primary" : ""}`}
            onClick={() => setSubTab("pulse")}
          >
            <ShieldAlert size={13} /> Coming / Reporting / Worsening ({pulseQ.data?.worsening_count ?? 0})
          </button>
          <button
            type="button"
            className={`btn btn-sm ${subTab === "enrolled" ? "btn-primary" : ""}`}
            onClick={() => setSubTab("enrolled")}
          >
            <Watch size={13} /> Enrolled Patients ({enrolledList.length})
          </button>
          <button
            type="button"
            className={`btn btn-sm ${subTab === "queue" ? "btn-primary" : ""}`}
            onClick={() => setSubTab("queue")}
          >
            <Activity size={13} /> Recovery Queue ({queueItems.length})
          </button>
          <button
            type="button"
            className="btn btn-sm"
            onClick={() => {
              pulseQ.refetch();
              overviewQ.refetch();
              queueQ.refetch();
            }}
          >
            <RefreshCw size={13} />
          </button>
        </div>
      </div>

      {subTab === "pulse" && (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: 12 }}>
            <div className="panel" style={{ padding: "12px 14px" }}>
              <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>Expected Follow-up / Coming</div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700, marginTop: 4 }}>
                {(pulseQ.data?.coming_summary?.expected_followup ?? 0) + (pulseQ.data?.coming_summary?.arrived_clinic ?? 0)}
              </div>
              <div style={{ fontSize: 11, color: "var(--ink-secondary)" }}>
                Readmitted (+1): {pulseQ.data?.coming_summary?.readmitted_unplanned ?? 0}
              </div>
            </div>
            <div className="panel" style={{ padding: "12px 14px" }}>
              <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>Actively Reporting</div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: "var(--moss)" }}>
                {(pulseQ.data?.reporting_summary?.reporting_active ?? 0) + (pulseQ.data?.reporting_summary?.manual_checkin ?? 0)}
              </div>
              <div style={{ fontSize: 11, color: "var(--ink-secondary)" }}>
                Silent / Unreported: {pulseQ.data?.reporting_summary?.silent_nonreporting ?? 0}
              </div>
            </div>
            <div className="panel" style={{ padding: "12px 14px" }}>
              <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>Worsening Symptoms</div>
              <div className="mono" style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: "var(--danger)" }}>
                {pulseQ.data?.worsening_count ?? 0}
              </div>
              <div style={{ fontSize: 11, color: "var(--ink-secondary)" }}>Prioritized for immediate clinician contact</div>
            </div>
          </div>

          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: 10 }}>
              Post-Prediction Cohort Pulse ({selectedWeek}) — Sorted by Worsening &amp; Risk
            </h3>
            {pulseQ.isLoading ? (
              <div className="panel-sub">Loading cohort pulse...</div>
            ) : (
              <div className="table-wrap">
                <table className="clinical">
                  <thead>
                    <tr>
                      <th>Encounter</th>
                      <th>Clinical Category</th>
                      <th>Risk</th>
                      <th>Arrival (Coming)</th>
                      <th>Reporting</th>
                      <th>Symptoms</th>
                      <th>+1 Label</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(pulseQ.data?.items || []).slice(0, 25).map((it: any) => {
                      const cat = it.clinical_risk_category;
                      const isWorse = it.effective_symptom_trajectory === "worsening" || it.arrival_status === "readmitted_unplanned";
                      return (
                        <tr key={it.encounter_id}>
                          <td className="mono">{it.encounter_id}</td>
                          <td>
                            <span
                              className={`badge ${
                                cat?.category_code === "SURGICAL_OPERATION"
                                  ? "badge-danger"
                                  : cat?.category_code === "MILD_FEBRILE_LOW_ACUITY"
                                  ? "badge-ok"
                                  : "badge-neutral"
                              }`}
                            >
                              {cat?.category_label || it.department}
                            </span>
                          </td>
                          <td className="mono">{(Number(it.calibrated_risk_score || 0) * 100).toFixed(1)}%</td>
                          <td className="mono" style={{ fontSize: 11.5 }}>{it.arrival_status || "expected_followup"}</td>
                          <td className="mono" style={{ fontSize: 11.5 }}>{it.effective_reporting_status}</td>
                          <td>
                            <span className={`badge ${isWorse ? "badge-danger" : "badge-neutral"}`}>
                              {it.effective_symptom_trajectory}
                            </span>
                          </td>
                          <td className="mono">
                            {it.observed_readmitted_30d === 1 ? "Readmitted (1)" : it.observed_readmitted_30d === 0 ? "Safe (0)" : "Open"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === "enrolled" && (
        <div className="grid-2" style={{ gap: 18, alignItems: "start" }}>
          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: 10 }}>Enrolled Cohort</h3>
            {enrolledList.length === 0 ? (
              <div className="panel-sub">
                No patients enrolled yet. Generate an enrollment code in Patient Registration and enroll from the Android app.
              </div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                {enrolledList.map((item) => {
                  const enr = item.enrollment || {};
                  const isSel = activePatient?.enrollment?.enrollment_id === enr.enrollment_id;
                  return (
                    <button
                      key={enr.enrollment_id}
                      type="button"
                      onClick={() => setSelectedEnrId(enr.enrollment_id)}
                      className="glass-subtle"
                      style={{
                        padding: "12px 14px",
                        textAlign: "left",
                        cursor: "pointer",
                        borderColor: isSel ? "var(--moss)" : undefined,
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                      }}
                    >
                      <div>
                        <div className="mono" style={{ fontSize: 12.5, fontWeight: 600 }}>
                          {enr.encounter_id} · {enr.patient_id}
                        </div>
                        <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>
                          Status: {enr.status} · Last sync: {item.latest_telemetry?.recorded_at || "Awaiting sync"}
                        </div>
                      </div>
                      <span className="badge badge-teal mono">{item.recovery_status || "MONITORING"}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="panel">
            <h3 className="panel-title" style={{ marginBottom: 10 }}>Patient Telemetry & Device State</h3>
            {!activePatient ? (
              <div className="panel-sub">Select an enrolled patient to inspect device sync and recovery signals.</div>
            ) : (
              <div style={{ display: "flex", flexDirection: "column", gap: 12 }}>
                <div className="glass-subtle" style={{ padding: 12 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                    <span className="mono" style={{ fontWeight: 600 }}>{activePatient.enrollment?.encounter_id}</span>
                    <span className="badge badge-neutral mono">
                      {activePatient.devices?.[0]?.device_model || "No device paired"}
                    </span>
                  </div>
                  <div style={{ fontSize: 12, color: "var(--ink-secondary)", marginTop: 6 }}>
                    Discharge Risk: <strong>{((activePatient.discharge_risk ?? 0) * 100).toFixed(1)}%</strong> ·
                    Recovery Score: <strong>{activePatient.recovery_score ?? "Pending"}</strong>
                  </div>
                </div>

                {activePatient.latest_telemetry ? (
                  <div style={{ display: "grid", gridTemplateColumns: "repeat(3, minmax(0, 1fr))", gap: 8 }}>
                    <div className="glass-subtle" style={{ padding: 10 }}>
                      <div className="mono" style={{ fontSize: 10, color: "var(--ink-muted)" }}>HEART RATE</div>
                      <div style={{ fontSize: 18, fontWeight: 600 }}>{activePatient.latest_telemetry.heart_rate_bpm ?? "—"} bpm</div>
                    </div>
                    <div className="glass-subtle" style={{ padding: 10 }}>
                      <div className="mono" style={{ fontSize: 10, color: "var(--ink-muted)" }}>SPO2</div>
                      <div style={{ fontSize: 18, fontWeight: 600 }}>{activePatient.latest_telemetry.spo2_pct ?? "—"}%</div>
                    </div>
                    <div className="glass-subtle" style={{ padding: 10 }}>
                      <div className="mono" style={{ fontSize: 10, color: "var(--ink-muted)" }}>STEPS</div>
                      <div style={{ fontSize: 18, fontWeight: 600 }}>{activePatient.latest_telemetry.steps ?? "—"}</div>
                    </div>
                  </div>
                ) : (
                  <div className="banner banner-warn">
                    <ShieldAlert size={15} />
                    <span>No live wearable telemetry uploaded yet. Synthetic scenario testing is available below.</span>
                  </div>
                )}

                {hasPermission("workflow:write") && (
                  <div style={{ display: "flex", gap: 8, flexWrap: "wrap", paddingTop: 6 }}>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={scenarioMut.isPending}
                      onClick={() =>
                        scenarioMut.mutate({
                          enrollment_id: activePatient.enrollment.enrollment_id,
                          scenario_name: "cardiac_decompensation_watch",
                        })
                      }
                    >
                      <Play size={12} /> Load Synthetic Watch Scenario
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
                      <CheckCircle2 size={12} /> Load Stable Recovery Scenario
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {subTab === "queue" && (
        <div className="panel">
          <h3 className="panel-title" style={{ marginBottom: 12 }}>Combined Recovery Priority Queue ({selectedWeek})</h3>
          {queueItems.length === 0 ? (
            <div className="panel-sub">No active recovery alerts for {selectedWeek}.</div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Encounter</th>
                    <th>Discharge Risk</th>
                    <th>Recovery Signal</th>
                    <th>Status</th>
                  </tr>
                </thead>
                <tbody>
                  {queueItems.map((q: any, idx: number) => (
                    <tr key={q.encounter_id || idx}>
                      <td className="mono">{q.encounter_id}</td>
                      <td className="mono">{q.discharge_risk != null ? `${(q.discharge_risk * 100).toFixed(1)}%` : "—"}</td>
                      <td>{q.summary || q.recovery_status || "Monitoring"}</td>
                      <td><span className="badge badge-neutral mono">{q.priority_band || q.status || "ACTIVE"}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
