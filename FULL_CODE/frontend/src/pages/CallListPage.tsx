import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FileDown, CheckCircle2, RefreshCw, AlertTriangle } from "lucide-react";
import { apiRequest, ApiError, downloadBlob } from "../api/client";
import type { WorklistResponse } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { PatientIntelligenceDrawer } from "../components/PatientIntelligenceDrawer";

export const CallListPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const [mode, setMode] = useState<"operational" | "official">("operational");
  const [capacity, setCapacity] = useState(50);
  const [search, setSearch] = useState("");
  const [tab, setTab] = useState<"selected" | "waitlist">("selected");
  const [selectedEncounter, setSelectedEncounter] = useState<string | null>(null);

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
      pushToast(`Generated ${res.mode} call list (${res.selected.length} rows).`, "ok");
      qc.invalidateQueries({ queryKey: ["worklists", selectedWeek] });
      qc.invalidateQueries({ queryKey: ["dashboard", selectedWeek] });
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Failed to generate worklist", "error"),
  });

  const approveMut = useMutation({
    mutationFn: (wlId: string) =>
      apiRequest<WorklistResponse>(`/api/v1/worklists/${encodeURIComponent(wlId)}/approve`, {
        method: "POST",
        body: JSON.stringify({ note: "Approved for Monday morning outreach" }),
      }),
    onSuccess: () => {
      pushToast("Worklist approved and locked.", "ok");
      qc.invalidateQueries({ queryKey: ["worklists", selectedWeek] });
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Approval failed", "error"),
  });

  const wl = detailQ.data;
  const rows = useMemo(() => {
    const src = tab === "selected" ? wl?.selected || [] : wl?.waitlist || [];
    if (!search.trim()) return src;
    const q = search.trim().toLowerCase();
    return src.filter((r: any) =>
      JSON.stringify(r).toLowerCase().includes(q)
    );
  }, [wl, tab, search]);

  return (
    <div>
      <div className="panel" style={{ marginBottom: 12, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
        <div style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
          <label htmlFor="wl-mode" style={{ fontSize: 12, fontWeight: 600 }}>Mode:</label>
          <select id="wl-mode" className="select" value={mode} onChange={(e) => setMode(e.target.value as any)}>
            <option value="operational">Operational (Unique Patients, Dedup HIGH)</option>
            <option value="official">Official Scorer Mode (Encounter-Level)</option>
          </select>

          <label htmlFor="wl-cap" style={{ fontSize: 12, fontWeight: 600 }}>Capacity:</label>
          <input
            id="wl-cap"
            type="number"
            min={1}
            max={200}
            className="input mono"
            style={{ width: 72 }}
            value={capacity}
            onChange={(e) => setCapacity(Number(e.target.value) || 50)}
          />

          <input
            className="input"
            placeholder="Filter ID, intervention, staff..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            style={{ width: 210 }}
          />
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          {hasPermission("worklist:write") && (
            <button
              type="button"
              className="btn btn-primary"
              disabled={genMut.isPending || wl?.status === "approved"}
              onClick={() => genMut.mutate()}
              title={wl?.status === "approved" ? "Approved worklist is locked against silent overwrite" : "Generate weekly call list"}
            >
              <RefreshCw size={14} /> {wl ? "Regenerate Draft" : "Generate Call List"}
            </button>
          )}
          {wl && wl.status !== "approved" && hasPermission("worklist:approve") && (
            <button type="button" className="btn" onClick={() => approveMut.mutate(wl.worklist_id)}>
              <CheckCircle2 size={14} /> Approve List
            </button>
          )}
          {wl && mode === "operational" && (
            <>
              <button
                type="button"
                className="btn"
                onClick={() =>
                  downloadBlob(`/api/v1/exports/${wl.worklist_id}/csv`, `${wl.worklist_id}.csv`).catch((e) =>
                    pushToast(e.message, "error")
                  )
                }
              >
                <FileDown size={14} /> CSV
              </button>
              <button
                type="button"
                className="btn"
                onClick={() =>
                  downloadBlob(`/api/v1/exports/${wl.worklist_id}/pdf`, `${wl.worklist_id}.pdf`).catch((e) =>
                    pushToast(e.message, "error")
                  )
                }
              >
                <FileDown size={14} /> 1-Page PDF
              </button>
            </>
          )}
        </div>
      </div>

      {wl && (
        <div className="banner banner-info" style={{ justifyContent: "space-between", flexWrap: "wrap" }}>
          <div>
            <strong>{wl.worklist_id}</strong> · Status: <span className="badge badge-teal">{wl.status}</span> ·
            Model: <span className="mono">{wl.model_version}</span> · Config: <span className="mono">{wl.config_version}</span> ·
            Selected: <strong>{wl.selected.length}/{wl.capacity}</strong>
            {mode === "operational" && ` · HIGH duplicates collapsed: ${wl.n_high_conf_duplicates_collapsed ?? 0}`}
          </div>
          {mode === "operational" && (
            <div style={{ display: "flex", gap: 6 }}>
              <button type="button" className={`btn btn-sm ${tab === "selected" ? "btn-primary" : ""}`} onClick={() => setTab("selected")}>
                Selected ({wl.selected.length})
              </button>
              <button type="button" className={`btn btn-sm ${tab === "waitlist" ? "btn-primary" : ""}`} onClick={() => setTab("waitlist")}>
                Waitlist ({wl.waitlist.length})
              </button>
            </div>
          )}
        </div>
      )}

      {!wl && !listQ.isLoading && (
        <div className="panel" style={{ textAlign: "center", padding: 28 }}>
          <p style={{ margin: "0 0 10px", color: "var(--text-secondary)" }}>
            No persisted {mode} call list exists yet for week <strong className="mono">{selectedWeek}</strong>.
          </p>
          {hasPermission("worklist:write") && (
            <button type="button" className="btn btn-primary" onClick={() => genMut.mutate()}>
              Generate Monday Morning Call List ({capacity} patients)
            </button>
          )}
        </div>
      )}

      {wl && (
        <div className="table-wrap">
          <table className="clinical">
            <thead>
              <tr>
                <th>#</th>
                <th>Encounter ID</th>
                <th>Patient / Entity</th>
                <th>Calibrated Risk</th>
                {mode === "operational" && (
                  <>
                    <th>Safety / Dup</th>
                    <th>Primary Intervention</th>
                    <th>Assigned Staff</th>
                    <th>Key Risk Contributors</th>
                    <th>Status</th>
                  </>
                )}
              </tr>
            </thead>
            <tbody>
              {rows.map((r: any, idx: number) => {
                const eid = mode === "operational" ? r.primary_encounter_id : r.encounter_id;
                const risk = mode === "operational" ? r.calibrated_risk_score : r.risk_score;
                return (
                  <tr
                    key={eid + idx}
                    className={selectedEncounter === eid ? "selected-row" : ""}
                    onClick={() => setSelectedEncounter(eid)}
                    style={{ cursor: "pointer" }}
                  >
                    <td className="mono">{r.rank || idx + 1}</td>
                    <td className="mono" style={{ fontWeight: 600, color: "var(--teal-700)" }}>{eid}</td>
                    <td className="mono" style={{ fontSize: 11.5 }}>
                      {mode === "operational" ? `${r.patient_ids?.[0] || ""} (${r.entity_patient_id})` : "Encounter mode"}
                    </td>
                    <td className="mono" style={{ fontWeight: 700 }}>{(Number(risk) * 100).toFixed(1)}%</td>
                    {mode === "operational" && (
                      <>
                        <td>
                          {r.requires_clinician_escalation && (
                            <span className="badge badge-danger"><AlertTriangle size={11} /> Esc</span>
                          )}{" "}
                          {r.duplicate_confidence !== "NONE" && (
                            <span className={`badge ${r.duplicate_confidence === "HIGH" ? "badge-teal" : "badge-warn"}`}>
                              {r.duplicate_confidence} DUP
                            </span>
                          )}
                        </td>
                        <td>{r.primary_intervention}</td>
                        <td>
                          <span className={`badge ${String(r.assigned_staff_slot).startsWith("DEFERRED") ? "badge-warn" : "badge-neutral"}`}>
                            {r.assigned_staff_slot}
                          </span>
                        </td>
                        <td style={{ maxWidth: 260, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={r.concise_risk_factors}>
                          {r.concise_risk_factors}
                        </td>
                        <td>{r.review_status}</td>
                      </>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <PatientIntelligenceDrawer encounterId={selectedEncounter} onClose={() => setSelectedEncounter(null)} />
    </div>
  );
};
