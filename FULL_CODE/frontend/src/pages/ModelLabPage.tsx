import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { apiRequest, ApiError } from "../api/client";
import { useToast } from "../context/ToastContext";

export const ModelLabPage: React.FC = () => {
  const { pushToast } = useToast();
  const verQ = useQuery({
    queryKey: ["model-verify"],
    queryFn: () => apiRequest<any>("/api/v1/model/verify"),
  });

  const [age, setAge] = useState(72);
  const [sex, setSex] = useState("M");
  const [dept, setDept] = useState("General Medicine");
  const [dxCode, setDxCode] = useState("I50.0");
  const [meds, setMeds] = useState(9);
  const [prior6m, setPrior6m] = useState(2);
  const [disp, setDisp] = useState("Home");
  const [fu, setFu] = useState("N");
  const [liveRes, setLiveRes] = useState<any | null>(null);

  const predMut = useMutation({
    mutationFn: () =>
      apiRequest<any>("/api/v1/predictions/single", {
        method: "POST",
        body: JSON.stringify({
          encounter_id: "PLAYGROUND-SYNTH",
          patient_id: "UHID-PLAYGROUND",
          admit_date: "2025-11-20",
          discharge_date: "2025-11-24",
          age,
          sex,
          payer_type: "PM-JAY (Ayushman Bharat)",
          admission_type: "Emergency",
          department: dept,
          primary_dx_code: dxCode,
          n_secondary_dx: 1,
          length_of_stay_days: 4,
          prior_admissions_6m: prior6m,
          prior_admissions_12m: prior6m + 1,
          prior_ed_visits_12m: 1,
          discharge_disposition: disp,
          n_discharge_medications: meds,
          followup_scheduled: fu || null,
        }),
      }),
    onSuccess: (res) => setLiveRes(res),
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Prediction failed", "error"),
  });

  if (verQ.isLoading) return <div className="panel">Loading Model Laboratory...</div>;
  if (verQ.isError) return <div className="banner banner-danger">{(verQ.error as Error).message}</div>;
  const d = verQ.data;
  const m = d.manifest;
  const hold = d.locked_holdout_evaluation;

  return (
    <div>
      <div className="banner banner-info">
        <span>
          <strong>Pipeline:</strong> Raw discharge record → ICD-10 &amp; lab cleaning → 95 engineered features → CatBoost ({m.model_version}) → Index-prior calibration → HIGH-confidence duplicate harmonization.
        </span>
      </div>

      <div className="grid-kpi">
        <div className="kpi-card">
          <div className="kpi-label">Model Identity</div>
          <div className="kpi-value" style={{ fontSize: 16 }}>{m.algorithm}</div>
          <div className="kpi-sub mono">{m.model_version} · {m.n_features} features</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Locked Holdout Primary</div>
          <div className="kpi-value">{hold.frozen_cb_d4_l2_10_cal.primary_score}</div>
          <div className="kpi-sub">Baseline: {hold.baseline_logreg.primary_score} (+{(hold.frozen_cb_d4_l2_10_cal.primary_score - hold.baseline_logreg.primary_score).toFixed(4)})</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Locked Recall@50 / ECE</div>
          <div className="kpi-value">{(hold.frozen_cb_d4_l2_10_cal.recall_at_50 * 100).toFixed(1)}% / {hold.frozen_cb_d4_l2_10_cal.ece}</div>
          <div className="kpi-sub">ROC-AUC: {hold.frozen_cb_d4_l2_10_cal.roc_auc}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Artifact Checksum</div>
          <div className="kpi-value mono" style={{ fontSize: 12 }}>{String(m.artifact_sha256).slice(0, 16)}...</div>
          <div className="kpi-sub">Verified: {String(d.verification_gate.checksum_verified)} · {Math.round(m.artifact_size_bytes / 1024)} KB</div>
        </div>
      </div>

      <div className="grid-2" style={{ marginBottom: 14 }}>
        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Phase 1 Benchmark Leaderboard (Strict Dev Cohort)</h2>
          </div>
          <div className="table-wrap">
            <table className="clinical">
              <thead>
                <tr>
                  <th>Model</th>
                  <th>Primary</th>
                  <th>AUC-PR</th>
                  <th>Recall@50</th>
                  <th>ECE</th>
                </tr>
              </thead>
              <tbody>
                {(d.phase1_leaderboard || []).map((row: any) => (
                  <tr key={row.model_name}>
                    <td className="mono">{row.model_name}</td>
                    <td className="mono">{row.strict_dev_primary}</td>
                    <td className="mono">{row.strict_dev_auc_pr}</td>
                    <td className="mono">{(row.strict_dev_recall50 * 100).toFixed(1)}%</td>
                    <td className="mono">{row.strict_dev_ece}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        <div className="panel">
          <div className="panel-header">
            <h2 className="panel-title">Live Synthetic Prediction Playground (Offline CatBoost)</h2>
          </div>
          <div style={{ display: "grid", gridTemplateColumns: "repeat(2, 1fr)", gap: 8, marginBottom: 10 }}>
            <label style={{ fontSize: 12 }}>Age <input type="number" className="input mono" style={{ width: "100%" }} value={age} onChange={(e) => setAge(Number(e.target.value))} /></label>
            <label style={{ fontSize: 12 }}>Sex <select className="select" style={{ width: "100%" }} value={sex} onChange={(e) => setSex(e.target.value)}><option value="M">M</option><option value="F">F</option></select></label>
            <label style={{ fontSize: 12 }}>Department <input className="input" style={{ width: "100%" }} value={dept} onChange={(e) => setDept(e.target.value)} /></label>
            <label style={{ fontSize: 12 }}>Primary ICD-10 / Abbr <input className="input mono" style={{ width: "100%" }} value={dxCode} onChange={(e) => setDxCode(e.target.value)} /></label>
            <label style={{ fontSize: 12 }}>Discharge Meds <input type="number" className="input mono" style={{ width: "100%" }} value={meds} onChange={(e) => setMeds(Number(e.target.value))} /></label>
            <label style={{ fontSize: 12 }}>Prior Admits (6m) <input type="number" className="input mono" style={{ width: "100%" }} value={prior6m} onChange={(e) => setPrior6m(Number(e.target.value))} /></label>
            <label style={{ fontSize: 12 }}>Disposition <select className="select" style={{ width: "100%" }} value={disp} onChange={(e) => setDisp(e.target.value)}><option value="Home">Home</option><option value="LAMA / DAMA (left against medical advice)">LAMA / DAMA</option></select></label>
            <label style={{ fontSize: 12 }}>Follow-up <select className="select" style={{ width: "100%" }} value={fu} onChange={(e) => setFu(e.target.value)}><option value="N">N</option><option value="Y">Y</option><option value="">Blank</option></select></label>
          </div>
          <button type="button" className="btn btn-primary" onClick={() => predMut.mutate()} disabled={predMut.isPending}>
            {predMut.isPending ? "Running inference..." : "Run Real Model Inference"}
          </button>

          {liveRes && (
            <div style={{ marginTop: 10, padding: 10, background: "var(--bg-subtle)", border: "1px solid var(--border)", borderRadius: 4 }}>
              <div>
                <strong>Calibrated Risk: {(liveRes.risk_score * 100).toFixed(1)}%</strong>{" "}
                <span className="mono" style={{ fontSize: 11.5 }}>(raw {(liveRes.raw_risk_score * 100).toFixed(1)}% · {liveRes.inference_ms} ms)</span>
              </div>
              <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 3 }}>{liveRes.duplicate_context_disclosure}</div>
            </div>
          )}
        </div>
      </div>

      <div className="panel">
        <div className="panel-header">
          <h2 className="panel-title">Reproducibility &amp; Validation Independence Disclosure</h2>
        </div>
        <div style={{ fontSize: 12.5, color: "var(--text-secondary)" }}>
          <div><strong>Training rows:</strong> {m.training_rows} · <strong>Command:</strong> <span className="mono">{d.reproduction_command}</span></div>
          <div style={{ marginTop: 4 }}><strong>Independence notice:</strong> Locked holdout (n={hold.n_encounters}) is semi-independent due to Phase 1 aggregate exposure; hidden test remains unseen.</div>
        </div>
      </div>
    </div>
  );
};
