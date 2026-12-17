import React, { useEffect, useState } from "react";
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
  const [nurseMax, setNurseMax] = useState<number>(22);
  const [pharmMax, setPharmMax] = useState<number>(15);
  const [enforceLimits, setEnforceLimits] = useState<boolean>(true);
  const [reason, setReason] = useState("Staff capacity & outreach configuration update");
  const [preview, setPreview] = useState<any | null>(null);

  useEffect(() => {
    const c = cfgQ.data;
    if (!c) return;
    setCap(c.prioritization?.default_weekly_capacity ?? 50);
    setWaitlist(c.prioritization?.reserve_waitlist_size ?? 15);
    setPharmAvail(Boolean(c.staff?.roles?.pharmacist?.available ?? true));
    setNurseMax(c.staff?.roles?.nurse?.max_weekly_patients ?? 22);
    setPharmMax(c.staff?.roles?.pharmacist?.max_weekly_patients ?? 15);
    setEnforceLimits(Boolean(c.staff?.enforce_staff_workload_limits ?? true));
  }, [cfgQ.data]);

  const mut = useMutation({
    mutationFn: (previewOnly: boolean) =>
      apiRequest<any>("/api/v1/config/update", {
        method: "POST",
        body: JSON.stringify({
          default_weekly_capacity: cap,
          reserve_waitlist_size: waitlist,
          pharmacist_available: pharmAvail,
          nurse_max_weekly_patients: nurseMax,
          pharmacist_max_weekly_patients: pharmMax,
          enforce_staff_workload_limits: enforceLimits,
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
        const replannedCnt = Array.isArray(res.agent_replanned) ? res.agent_replanned.length : 0;
        pushToast(
          replannedCnt > 0
            ? `Updated v${res.config.version} and replanned ${replannedCnt} pending agent task(s).`
            : `Configuration updated to v${res.config.version}.`,
          "ok"
        );
        qc.invalidateQueries({ queryKey: ["config"] });
        qc.invalidateQueries({ queryKey: ["dashboard"] });
        qc.invalidateQueries({ queryKey: ["staff"] });
        qc.invalidateQueries({ queryKey: ["agent-activity"] });
        qc.invalidateQueries({ queryKey: ["wearables-overview"] });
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
              <h2 className="panel-title">Hospital Capacity &amp; Staffing Limits</h2>
              <div className="panel-sub">Configure weekly outreach limits, per-staff patient guardrails, and pharmacist availability</div>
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
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>Max Weekly Patients / Nurse</div>
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>Protects each ward nurse from overload (default 22)</div>
              </div>
              <input type="number" className="input mono" style={{ width: 92, textAlign: "right" }} value={nurseMax} onChange={(e) => setNurseMax(Number(e.target.value))} aria-label="Max Weekly Patients per Nurse" />
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "12px 0", borderBottom: "1px solid var(--hairline)" }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>Max Weekly Patients / Pharmacist</div>
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>Overflow defers safely instead of reassigning to nurses</div>
              </div>
              <input type="number" className="input mono" style={{ width: 92, textAlign: "right" }} value={pharmMax} onChange={(e) => setPharmMax(Number(e.target.value))} aria-label="Max Weekly Patients per Pharmacist" />
            </div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, padding: "12px 0", borderBottom: "1px solid var(--hairline)" }}>
              <div>
                <div style={{ fontWeight: 600, fontSize: 13.5 }}>Enforce Per-Staff Workload Limits</div>
                <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>Prevent overload by safely deferring overflow tasks</div>
              </div>
              <input type="checkbox" checked={enforceLimits} onChange={(e) => setEnforceLimits(e.target.checked)} aria-label="Enforce Per-Staff Workload Limits" style={{ width: 18, height: 18, accentColor: "var(--accent)" }} />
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
                <button type="button" className="btn btn-primary" onClick={() => mut.mutate(false)}>Save &amp; Replan</button>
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
