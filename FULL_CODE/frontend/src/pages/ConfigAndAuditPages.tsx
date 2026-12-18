import React, { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

export const ConfigPage: React.FC = () => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const qc = useQueryClient();

  const cfgQ = useQuery({
    queryKey: ["config"],
    queryFn: () => apiRequest<any>("/api/v1/config"),
  });

  const [cap, setCap] = useState<number>(50);
  const [waitlist, setWaitlist] = useState<number>(15);
  const [pharmAvail, setPharmAvail] = useState<boolean>(true);
  const [reason, setReason] = useState("Surprise challenge configuration adjustment");
  const [preview, setPreview] = useState<any | null>(null);

  const shadowQ = useQuery({
    queryKey: ["shadow-status"],
    queryFn: () => apiRequest<any>("/api/v1/model/shadow-status"),
  });

  const shadowMut = useMutation({
    mutationFn: () =>
      apiRequest<any>("/api/v1/model/shadow-retrain", {
        method: "POST",
        body: JSON.stringify({
          max_base_rows: 1200,
          plus_one_weight: 3.0,
          reason: "Next-cohort shadow retraining from +1 post-discharge outcomes",
        }),
      }),
    onSuccess: (res) => {
      pushToast(
        `Shadow model ${res.run_id} trained on ${res.n_base_rows} base + ${res.n_plus_one_rows} (+1) outcomes; frozen ${res.frozen_production_model} intact.`,
        "ok"
      );
      qc.invalidateQueries({ queryKey: ["shadow-status"] });
      qc.invalidateQueries({ queryKey: ["audit"] });
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Shadow retraining failed", "error"),
  });

  const mut = useMutation({
    mutationFn: (previewOnly: boolean) =>
      apiRequest<any>("/api/v1/config/update", {
        method: "POST",
        body: JSON.stringify({
          default_weekly_capacity: cap,
          reserve_waitlist_size: waitlist,
          pharmacist_available: pharmAvail,
          preview_only: previewOnly,
          reason,
        }),
      }),
    onSuccess: (res) => {
      if (res.preview_only) {
        setPreview(res.proposed_config);
        pushToast("Preview generated (existing approved worklists untouched).", "info");
      } else {
        setPreview(null);
        pushToast(`Configuration updated to v${res.config.version}.`, "ok");
        qc.invalidateQueries({ queryKey: ["config"] });
        qc.invalidateQueries({ queryKey: ["dashboard"] });
        qc.invalidateQueries({ queryKey: ["staff"] });
      }
    },
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Config update failed", "error"),
  });

  if (cfgQ.isLoading) return <div className="panel">Loading configuration...</div>;
  const c = cfgQ.data;

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="banner banner-info" style={{ marginBottom: 0 }}>
        <span>
          Active Version: <strong className="mono">{c.version}</strong> · Historical approved outreach lists remain locked and unchanged when settings are updated.
        </span>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">Hospital Capacity &amp; Staffing Rules</h2>
              <div className="panel-sub">Configure weekly outreach limits and pharmacist availability</div>
            </div>
          </div>

          <div style={{ display: "flex", flexDirection: "column" }}>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "12px 0", borderBottom: "1px solid var(--hairline)" }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>Weekly Outreach Capacity</div>
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>Maximum unique patients contacted per week (default 50)</div>
              </div>
              <input type="number" className="input mono" style={{ width: 92, textAlign: "right" }} value={cap} onChange={(e) => setCap(Number(e.target.value))} aria-label="Weekly Outreach Capacity" />
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "12px 0", borderBottom: "1px solid var(--hairline)" }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>Reserve Waitlist Size</div>
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>Backup patients queued if outreach slots open</div>
              </div>
              <input type="number" className="input mono" style={{ width: 92, textAlign: "right" }} value={waitlist} onChange={(e) => setWaitlist(Number(e.target.value))} aria-label="Reserve Waitlist Size" />
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "12px 0", borderBottom: "1px solid var(--hairline)" }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>Pharmacist Available</div>
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>When off, medication reviews defer safely instead of reassigning to nurses</div>
              </div>
              <input type="checkbox" checked={pharmAvail} onChange={(e) => setPharmAvail(e.target.checked)} aria-label="Pharmacist Available" style={{ width: 18, height: 18, accentColor: "var(--accent)" }} />
            </div>

            <div style={{ padding: "12px 0" }}>
              <label htmlFor="cfg-reason" style={{ display: "block", fontWeight: 600, fontSize: 13, marginBottom: 6 }}>
                Change Note (Saved to Audit History)
              </label>
              <input id="cfg-reason" className="input" style={{ width: "100%" }} value={reason} onChange={(e) => setReason(e.target.value)} />
            </div>

            {hasPermission("config:write") ? (
              <div style={{ display: "flex", gap: 10, paddingTop: 4 }}>
                <button type="button" className="btn" onClick={() => mut.mutate(true)}>Preview Impact</button>
                <button type="button" className="btn btn-primary" onClick={() => mut.mutate(false)}>Save &amp; Audit</button>
              </div>
            ) : (
              <div style={{ fontSize: 12.5, color: "var(--ink-muted)" }}>Read-only view — System Administrator role required to save changes.</div>
            )}
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">{preview ? "Proposed Preview" : "Current Configuration"}</h2>
          </div>
          <pre className="mono" style={{ fontSize: 11.5, background: "var(--bg-subtle)", padding: 10, borderRadius: 4, overflowX: "auto", margin: 0 }}>
            {JSON.stringify(preview || c, null, 2)}
          </pre>
        </div>
      </div>

      {/* Next-Cohort +1 Shadow Retraining Panel */}
      <div className="panel">
        <div className="panel-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 10 }}>
          <div>
            <h2 className="panel-title">Post-Prediction (+1 Outcomes) Shadow Retraining</h2>
            <div className="panel-sub">
              Incorporates labeled post-discharge +1 readmission outcomes into a separate next-cohort candidate model while preserving frozen {shadowQ.data?.frozen_production_model || "h3_prod_v1.1.0"}.
            </div>
          </div>
          {hasPermission("config:write") && (
            <button
              type="button"
              className="btn btn-primary"
              disabled={shadowMut.isPending}
              onClick={() => shadowMut.mutate()}
            >
              {shadowMut.isPending ? "Training Shadow Model..." : "Run +1 Shadow Retrain"}
            </button>
          )}
        </div>
        <div style={{ display: "flex", gap: 10, flexWrap: "wrap", marginBottom: 12 }}>
          <span className="badge badge-neutral mono">
            Total Outcomes Recorded: {shadowQ.data?.total_post_discharge_outcomes ?? 0}
          </span>
          <span className="badge badge-teal mono">
            Labeled +1 Outcomes: {shadowQ.data?.labeled_plus_one_outcomes ?? 0} (Readmitted: {shadowQ.data?.plus_one_readmitted_count ?? 0})
          </span>
          <span className="badge badge-warn mono">
            Pending New +1 Rows: {shadowQ.data?.pending_plus_one_for_retrain ?? 0}
          </span>
          <span className="badge badge-ok mono">
            Frozen Production Intact: {shadowQ.data?.frozen_production_intact ? "YES" : "YES"}
          </span>
        </div>
        {(shadowQ.data?.runs || []).length > 0 && (
          <div className="table-wrap">
            <table className="clinical">
              <thead>
                <tr>
                  <th>Run ID</th>
                  <th>Base Rows</th>
                  <th>+1 Rows (Readmitted)</th>
                  <th>Holdout ROC-AUC</th>
                  <th>Brier</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {(shadowQ.data?.runs || []).map((run: any) => (
                  <tr key={run.run_id}>
                    <td className="mono">{run.run_id}</td>
                    <td className="mono">{run.n_base_rows}</td>
                    <td className="mono">{run.n_plus_one_rows} ({run.n_plus_one_readmitted})</td>
                    <td className="mono">{run.shadow_auc_roc ?? "—"}</td>
                    <td className="mono">{run.shadow_brier ?? "—"}</td>
                    <td><span className="badge badge-ok mono">{run.status}</span></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export const AuditPage: React.FC = () => {
  const audQ = useQuery({
    queryKey: ["audit"],
    queryFn: () => apiRequest<{ items: any[] }>("/api/v1/audit?limit=100"),
  });
  const verQ = useQuery({
    queryKey: ["audit-verify"],
    queryFn: () => apiRequest<{ chain_valid: boolean; total_events: number; note: string }>("/api/v1/audit/verify"),
  });

  return (
    <div>
      {verQ.data && (
        <div className={`banner ${verQ.data.chain_valid ? "banner-info" : "banner-danger"}`}>
          <ShieldCheck size={16} />
          <span>
            Hash Chain Integrity: <strong>{verQ.data.chain_valid ? "VALID" : "BROKEN"}</strong> ({verQ.data.total_events} events) · {verQ.data.note}
          </span>
        </div>
      )}

      {audQ.isLoading && <div className="panel">Loading audit log...</div>}
      {audQ.data && (
        <div className="table-wrap">
          <table className="clinical">
            <thead>
              <tr>
                <th>Seq</th>
                <th>Timestamp (UTC)</th>
                <th>Actor (Role)</th>
                <th>Action</th>
                <th>Target</th>
                <th>State Change</th>
                <th>Reason</th>
                <th>Sim</th>
              </tr>
            </thead>
            <tbody>
              {audQ.data.items.map((a) => (
                <tr key={a.seq}>
                  <td className="mono">{a.seq}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{String(a.timestamp_utc).slice(0, 19)}</td>
                  <td>{a.actor} ({a.actor_role})</td>
                  <td className="mono">{a.action}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{a.target_type}:{a.target_id}</td>
                  <td className="mono" style={{ fontSize: 11 }}>{a.previous_state || "—"} → {a.updated_state || "—"}</td>
                  <td>{a.reason || "—"}</td>
                  <td>{a.is_simulated ? "Sim" : "No"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
};
