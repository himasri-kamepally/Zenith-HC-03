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
    <div>
      <div className="banner banner-info">
        <span>Active Config Version: <strong className="mono">{c.version}</strong> · Approved historical worklists remain locked and unchanged when configuration changes.</span>
      </div>

      <div className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Surprise Challenge Controls</h2>
          </div>
          <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
            <label style={{ fontSize: 12.5 }}>
              Default Weekly Outreach Capacity (default 50):
              <input type="number" className="input mono" style={{ width: "100%", marginTop: 3 }} value={cap} onChange={(e) => setCap(Number(e.target.value))} />
            </label>
            <label style={{ fontSize: 12.5 }}>
              Waitlist Size:
              <input type="number" className="input mono" style={{ width: "100%", marginTop: 3 }} value={waitlist} onChange={(e) => setWaitlist(Number(e.target.value))} />
            </label>
            <label style={{ fontSize: 12.5, display: "flex", alignItems: "center", gap: 8 }}>
              <input type="checkbox" checked={pharmAvail} onChange={(e) => setPharmAvail(e.target.checked)} />
              Pharmacist Available (if unchecked, med reconciliation defers safely)
            </label>
            <label style={{ fontSize: 12.5 }}>
              Audit Reason:
              <input className="input" style={{ width: "100%", marginTop: 3 }} value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
            {hasPermission("config:write") ? (
              <div style={{ display: "flex", gap: 8 }}>
                <button type="button" className="btn" onClick={() => mut.mutate(true)}>Preview Changes</button>
                <button type="button" className="btn btn-primary" onClick={() => mut.mutate(false)}>Apply &amp; Audit</button>
              </div>
            ) : (
              <div style={{ fontSize: 12, color: "var(--text-muted)" }}>Read-only view (admin role required to apply changes).</div>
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
