import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileDown, CheckCircle2, RefreshCw, AlertTriangle, Search, Info } from "lucide-react";
import { apiRequest, ApiError, downloadBlob } from "../api/client";
import type { WorklistResponse } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { PatientIntelligenceDrawer } from "../components/PatientIntelligenceDrawer";
import { PatientsPage } from "./PatientsPage";

function riskBadge(prob: number): { label: string; cls: string } {
  if (prob >= 0.20) return { label: "High", cls: "badge-danger" };
  if (prob >= 0.10) return { label: "Elevated", cls: "badge-warn" };
  return { label: "Lower", cls: "badge-ok" };
}

export const CallListPage: React.FC<{ selectedWeek: string; initialTab?: "selected" | "waitlist" | "registry" }> = ({
  selectedWeek,
  initialTab = "selected",
}) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const [mode, setMode] = useState<"operational" | "official">("operational");
  const [capacity, setCapacity] = useState(50);
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState<"selected" | "waitlist" | "registry">(initialTab);
  const [quickFilter, setQuickFilter] = useState<"all" | "safety" | "nurse" | "pharmacist">("all");
  const [selectedEncounter, setSelectedEncounter] = useState<string | null>(null);
  const [showAdvancedControls, setShowAdvancedControls] = useState(false);

  const listQ = useQuery({
    queryKey: ["worklists", selectedWeek],
    queryFn: () => apiRequest<{ items: any[] }>(`/api/v1/worklists?week=${encodeURIComponent(selectedWeek)}`),
    enabled: Boolean(selectedWeek),
  });

  const matchingWlMeta = useMemo(
    () => (listQ.data?.items || []).find((w) => w.mode === mode),
    [listQ.data, mode]
  );

  const detailQ = useQuery({
    queryKey: ["worklist-detail", matchingWlMeta?.worklist_id],
    queryFn: () => apiRequest<WorklistResponse>(`/api/v1/worklists/${encodeURIComponent(matchingWlMeta.worklist_id)}`),
    enabled: Boolean(matchingWlMeta?.worklist_id),
  });

  const genMut = useMutation({
    mutationFn: () =>
      apiRequest<WorklistResponse>("/api/v1/worklists/generate", {
        method: "POST",
        body: JSON.stringify({ discharge_week_start: selectedWeek, capacity, waitlist_size: 15, mode }),
      }),
    onSuccess: (res) => {
      pushToast(`Updated ${res.mode === "operational" ? "unique-patient" : "official"} priority list (${res.selected.length} patients).`, "ok");
      qc.invalidateQueries({ queryKey: ["worklists", selectedWeek] });
      qc.invalidateQueries({ queryKey: ["dashboard", selectedWeek] });
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Failed to generate priority list", "error"),
  });

  const approveMut = useMutation({
    mutationFn: (wlId: string) =>
      apiRequest<WorklistResponse>(`/api/v1/worklists/${encodeURIComponent(wlId)}/approve`, {
        method: "POST",
        body: JSON.stringify({ note: "Approved for Monday morning outreach" }),
      }),
    onSuccess: () => {
      pushToast("Weekly outreach list approved and locked.", "ok");
      qc.invalidateQueries({ queryKey: ["worklists", selectedWeek] });
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Approval failed", "error"),
  });

  const wl = detailQ.data;
  const stats = useMemo(() => {
    const sel = wl?.selected || [];
    const avgRisk = sel.length ? sel.reduce((a: number, r: any) => a + (r.calibrated_risk_score || 0), 0) / sel.length : 0;
    const escalations = sel.filter((r: any) => r.requires_clinician_escalation).length;
    return { count: sel.length, avgRisk, escalations };
  }, [wl]);

  const rows = useMemo(() => {
    let src = tab === "selected" ? wl?.selected || [] : wl?.waitlist || [];
    if (mode === "operational") {
      if (quickFilter === "safety") src = src.filter((r: any) => r.requires_clinician_escalation);
      if (quickFilter === "nurse") src = src.filter((r: any) => r.assigned_role === "nurse");
      if (quickFilter === "pharmacist") src = src.filter((r: any) => r.assigned_role === "pharmacist");
    }
    if (!search.trim()) return src;
    const q = search.trim().toLowerCase();
    return src.filter((r: any) => JSON.stringify(r).toLowerCase().includes(q));
  }, [wl, tab, search, quickFilter, mode]);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
      {/* Top Workspace Bar: Segmented View + Primary Actions */}
      <div className="panel" style={{ padding: "14px 18px", display: "flex", flexDirection: "column", gap: 12 }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div className="segmented" role="tablist" aria-label="Patient list views">
            <button
              type="button"
              role="tab"
              aria-selected={tab === "selected"}
              className={`segmented-btn ${tab === "selected" ? "active" : ""}`}
              onClick={() => setTab("selected")}
            >
              Selected for Outreach ({wl?.selected.length ?? 0})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "waitlist"}
              className={`segmented-btn ${tab === "waitlist" ? "active" : ""}`}
              onClick={() => setTab("waitlist")}
            >
              Reserve Waitlist ({wl?.waitlist.length ?? 0})
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={tab === "registry"}
              className={`segmented-btn ${tab === "registry" ? "active" : ""}`}
              onClick={() => setTab("registry")}
            >
              All Discharged Patients
            </button>
          </div>

          {tab !== "registry" && (
            <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
              {wl && (
                <>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => downloadBlob(`/api/v1/exports/${wl.worklist_id}/csv`, `${wl.worklist_id}.csv`)}
                  >
                    <FileDown size={14} /> Export CSV
                  </button>
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={() => downloadBlob(`/api/v1/exports/${wl.worklist_id}/pdf`, `${wl.worklist_id}.pdf`)}
                  >
                    <FileDown size={14} /> 1-Page Call List PDF
                  </button>
                </>
              )}

              {wl && wl.status !== "approved" && hasPermission("worklist:approve") && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={approveMut.isPending}
                  onClick={() => approveMut.mutate(wl.worklist_id)}
                >
                  <CheckCircle2 size={14} /> Approve Weekly List
                </button>
              )}

              {hasPermission("worklist:write") && (
                <button
                  type="button"
                  className="btn btn-primary btn-sm"
                  disabled={genMut.isPending}
                  onClick={() => genMut.mutate()}
                >
                  <RefreshCw size={14} /> {wl ? "Refresh Draft" : "Build Weekly List"}
                </button>
              )}
            </div>
          )}
        </div>

        {tab !== "registry" && (
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap", flex: "1 1 320px" }}>
              <div style={{ position: "relative", flex: "1 1 230px", maxWidth: 320 }}>
                <Search size={14} style={{ position: "absolute", left: 11, top: "50%", transform: "translateY(-50%)", color: "var(--text-muted)" }} />
                <input
                  className="input"
                  style={{ width: "100%", paddingLeft: 32 }}
                  placeholder="Search patient, stay, action..."
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  aria-label="Filter priority patients"
                />
              </div>
              {mode === "operational" && (
                <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                  {[
                    { id: "all", label: "All" },
                    { id: "safety", label: "Safety Review" },
                    { id: "nurse", label: "Nurses" },
                    { id: "pharmacist", label: "Pharmacist" },
                  ].map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      className={`btn btn-sm ${quickFilter === f.id ? "btn-primary" : ""}`}
                      onClick={() => setQuickFilter(f.id as any)}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
              {wl && (
                <span style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
                  Status: <strong style={{ color: wl.status === "approved" ? "var(--ok-700)" : "var(--teal-700)" }}>{wl.status === "approved" ? "Approved & Locked" : "Draft"}</strong>
                  {mode === "operational" && wl.n_high_conf_duplicates_collapsed ? (
                    <> · <strong>{wl.n_high_conf_duplicates_collapsed}</strong> duplicate stays grouped</>
                  ) : null}
                </span>
              )}
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => setShowAdvancedControls((s) => !s)}
              >
                {showAdvancedControls ? "Hide List Options" : "List Options"}
              </button>
            </div>
          </div>
        )}

        {tab !== "registry" && showAdvancedControls && (
          <div style={{ paddingTop: 10, borderTop: "1px solid var(--border)", display: "flex", gap: 12, flexWrap: "wrap", alignItems: "center" }}>
            <label style={{ fontSize: 12.5, fontWeight: 600 }}>
              Ranking Mode:{" "}
              <select className="select" value={mode} onChange={(e) => setMode(e.target.value as any)}>
                <option value="operational">Unique Patients (Recommended for Outreach)</option>
                <option value="official">All Encounters (Official Scoring View)</option>
              </select>
            </label>
            <label style={{ fontSize: 12.5, fontWeight: 600 }}>
              Weekly Capacity:{" "}
              <input
                type="number"
                className="input mono"
                style={{ width: 76 }}
                min={1}
                max={500}
                value={capacity}
                onChange={(e) => setCapacity(Number(e.target.value))}
              />
            </label>
            <span style={{ fontSize: 12, color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 5 }}>
              <Info size={13} /> Operational mode prevents calling the same patient twice when duplicate registrations exist.
            </span>
          </div>
        )}
      </div>

      {/* Quiet Operational Summary Strip */}
      {tab !== "registry" && wl && mode === "operational" && (
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            flexWrap: "wrap",
            gap: 12,
            padding: "10px 16px",
            borderRadius: "var(--radius)",
            background: "var(--apple-surface-subtle)",
            border: "1px solid var(--hairline)",
            fontSize: 13,
          }}
        >
          <div>
            Showing <strong>{rows.length}</strong> prioritized patients for <strong>{selectedWeek}</strong> · Average 30-day risk{" "}
            <strong className="mono">{(stats.avgRisk * 100).toFixed(1)}%</strong>
          </div>
          <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            {wl.tier_summary && (
              <>
                <span className="badge badge-danger mono">P1 Urgent Calls: {wl.tier_summary.P1 ?? 0}</span>
                <span className="badge badge-warn mono">P2 Follow-Up Calls: {wl.tier_summary.P2 ?? 0}</span>
                <span className="badge badge-ok mono">P3 No Call Needed: {wl.tier_summary.P3 ?? 0}</span>
              </>
            )}
            <span className="badge badge-danger">{stats.escalations} Safety Reviews</span>
            <span style={{ fontSize: 12, color: "var(--ink-muted)" }}>Click any patient row to view AI &amp; surgical analysis</span>
          </div>
        </div>
      )}

      {/* Content */}
      {tab === "registry" ? (
        <PatientsPage selectedWeek={selectedWeek} embedded />
      ) : listQ.isLoading || detailQ.isLoading ? (
        <div className="panel">Loading priority patients for {selectedWeek}...</div>
      ) : !wl ? (
        <div className="panel" style={{ textAlign: "center", padding: "36px 20px" }}>
          <h3 style={{ margin: "0 0 6px" }}>No outreach list built for {selectedWeek} yet</h3>
          <p style={{ margin: "0 0 14px", color: "var(--text-secondary)", fontSize: 13 }}>
            Build this week’s 50-patient priority list to see who needs outreach first and why.
          </p>
          {hasPermission("worklist:write") && (
            <button type="button" className="btn btn-primary" onClick={() => genMut.mutate()}>
              Build Weekly List
            </button>
          )}
        </div>
      ) : mode === "official" ? (
        <div className="table-wrap">
          <table className="clinical">
            <thead>
              <tr>
                <th>Rank</th>
                <th>Encounter</th>
                <th>30-Day Risk</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((r: any) => (
                <tr key={r.encounter_id} onClick={() => setSelectedEncounter(r.encounter_id)} style={{ cursor: "pointer" }}>
                  <td className="mono">#{r.weekly_rank}</td>
                  <td className="mono">{r.encounter_id}</td>
                  <td className="mono"><strong>{(r.risk_score * 100).toFixed(1)}%</strong></td>
                  <td>
                    <button type="button" className="btn btn-sm" onClick={(e) => { e.stopPropagation(); setSelectedEncounter(r.encounter_id); }}>
                      Inspect Patient
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="table-wrap">
          <table className="clinical">
            <thead>
              <tr>
                <th>Priority</th>
                <th>Patient &amp; Stay</th>
                <th>30-Day Risk</th>
                <th>Why Prioritized</th>
                <th>Recommended Action</th>
                <th>Assigned To</th>
                <th>Review &amp; Safety</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 ? (
                <tr>
                  <td colSpan={7} style={{ textAlign: "center", padding: 24, color: "var(--text-muted)" }}>
                    No patients match your search filter.
                  </td>
                </tr>
              ) : (
                rows.map((r: any) => {
                  const rb = riskBadge(r.calibrated_risk_score);
                  const deferred = String(r.assigned_staff_slot || "").includes("DEFERRED");
                  const tierCls = r.call_tier === "P1" ? "badge-danger" : r.call_tier === "P2" ? "badge-warn" : "badge-ok";
                  const catCls =
                    r.clinical_risk_category_code === "SURGICAL_OPERATION"
                      ? "badge-danger"
                      : r.clinical_risk_category_code === "MILD_FEBRILE_LOW_ACUITY"
                      ? "badge-ok"
                      : "badge-neutral";
                  return (
                    <tr
                      key={r.primary_encounter_id}
                      onClick={() => setSelectedEncounter(r.primary_encounter_id)}
                      className={selectedEncounter === r.primary_encounter_id ? "selected-row" : ""}
                      style={{ cursor: "pointer" }}
                    >
                      <td className="mono" style={{ fontWeight: 700 }}>
                        <div>#{r.rank}</div>
                        <span className={`badge ${tierCls} mono`} style={{ fontSize: 10, marginTop: 3 }}>
                          {r.call_tier || (r.call_required === false ? "P3" : "P2")}
                          {r.call_required === false ? " · No Call" : ""}
                        </span>
                      </td>
                      <td>
                        <div className="mono" style={{ fontWeight: 600, color: "var(--teal-700)" }}>{r.primary_encounter_id}</div>
                        <div style={{ fontSize: 11.5, color: "var(--text-muted)" }}>
                          Patient {r.entity_patient_id}
                          {r.source_encounter_ids?.length > 1 && (
                            <span className="badge badge-warn" style={{ marginLeft: 6 }}>
                              {r.source_encounter_ids.length} stays grouped
                            </span>
                          )}
                        </div>
                        {r.clinical_risk_category && (
                          <span className={`badge ${catCls}`} style={{ fontSize: 10, marginTop: 4 }}>
                            {r.clinical_risk_category}
                          </span>
                        )}
                      </td>
                      <td>
                        <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 105 }}>
                          <span className={`badge ${rb.cls} mono`} style={{ alignSelf: "flex-start" }}>
                            {(r.calibrated_risk_score * 100).toFixed(1)}% · {rb.label}
                          </span>
                          <div style={{ height: 4, width: 96, borderRadius: 99, background: "rgba(0,0,0,0.06)", overflow: "hidden" }}>
                            <div style={{ height: "100%", width: `${Math.min(100, r.calibrated_risk_score * 140)}%`, background: r.calibrated_risk_score >= 0.2 ? "var(--danger)" : r.calibrated_risk_score >= 0.1 ? "var(--warn)" : "var(--ok)", borderRadius: 99 }} />
                          </div>
                        </div>
                      </td>
                      <td style={{ maxWidth: 270, fontSize: 12.5, color: "var(--ink-secondary)" }}>
                        <div style={{ display: "-webkit-box", WebkitLineClamp: 2, WebkitBoxOrient: "vertical", overflow: "hidden" }}>
                          {r.concise_risk_factors}
                        </div>
                      </td>
                      <td style={{ fontWeight: 600, fontSize: 12.5 }}>
                        {r.primary_intervention}
                      </td>
                      <td>
                        <span className={`badge ${deferred ? "badge-warn" : "badge-neutral"}`}>
                          {deferred ? "Deferred (No Pharmacist)" : r.assigned_staff_slot}
                        </span>
                      </td>
                      <td>
                        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", alignItems: "center" }}>
                          {r.requires_clinician_escalation && (
                            <span className="badge badge-danger" title="Requires clinician safety review">
                              <AlertTriangle size={11} /> Safety Review
                            </span>
                          )}
                          <span style={{ display: "inline-flex", alignItems: "center", gap: 5, fontSize: 12, color: "var(--ink-secondary)" }}>
                            <span style={{ width: 7, height: 7, borderRadius: 99, background: r.review_status.toLowerCase().includes("approved") ? "var(--ok)" : "var(--warn)" }} />
                            {r.review_status}
                          </span>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      )}

      <PatientIntelligenceDrawer encounterId={selectedEncounter} onClose={() => setSelectedEncounter(null)} />
    </div>
  );
};
