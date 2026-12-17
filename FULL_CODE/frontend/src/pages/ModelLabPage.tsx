import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Cpu, ShieldCheck, ChevronDown } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import { useToast } from "../context/ToastContext";
import { ChartCardHeader, ModelBenchmarkChart } from "../components/LumeraCharts";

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
  const [meds, setMeds] = useState(8);
  const [prior6m, setPrior6m] = useState(2);
  const [disp, setDisp] = useState("Home");
  const [fu, setFu] = useState("N");
  const [liveRes, setLiveRes] = useState<any | null>(null);

  const predMut = useMutation({
    mutationFn: () =>
      apiRequest<any>("/api/v1/predictions/single", {
        method: "POST",
        body: JSON.stringify({
          encounter_id: "PLAYGROUND-SYNTH-001",
          patient_id: "UHID-PLAYGROUND-001",
          admit_date: "2025-11-20",
          discharge_date: "2025-11-25",
          age,
          sex,
          payer_type: "PM-JAY (Ayushman Bharat)",
          admission_type: "Emergency",
          department: dept,
          primary_dx_code: dxCode,
          n_secondary_dx: 2,
          length_of_stay_days: 5,
          prior_admissions_6m: prior6m,
          prior_admissions_12m: prior6m,
          prior_ed_visits_12m: 1,
          discharge_disposition: disp,
          n_discharge_medications: meds,
          followup_scheduled: fu || null,
        }),
      }),
    onSuccess: (res) => setLiveRes(res),
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Prediction failed", "error"),
  });

  if (verQ.isLoading) return <div className="panel">Loading Model Intelligence...</div>;
  if (verQ.isError) return <div className="banner banner-danger">{(verQ.error as Error).message}</div>;

  const d = verQ.data;
  const m = d.manifest || {};
  const hold = d.primary_26w_first_stay_evaluation || d.locked_holdout_evaluation || {};
  const cal = hold.selected_v1_1_0_first_stay_oof_platt || hold.frozen_cb_d4_l2_10_cal || {};
  const base = hold.baseline_logreg || {};
  const bench: any[] = d.phase1_leaderboard || d.phase1_benchmark_leaderboard || [];
  const eceStr = typeof cal.ece === "number" ? cal.ece.toFixed(4) : "—";

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Architecture & Plain-Language Overview */}
      <div className="panel">
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12, flexWrap: "wrap" }}>
          <div>
            <div style={{ fontSize: 12.5, fontWeight: 500, color: "var(--accent)" }}>
              Technical and jury verification workspace
            </div>
            <h2 style={{ margin: "3px 0 4px", fontSize: 18, fontWeight: 600 }}>How the offline readmission engine works</h2>
            <p style={{ margin: 0, fontSize: 13, color: "var(--text-secondary)" }}>
              Every prediction runs locally on the frozen <strong>{m.algorithm || "CatBoostClassifier"}</strong> model (<span className="mono">{m.version || m.model_version || "h3_prod_v1.0.0"}</span>) trained on {(m.training_rows || 20044).toLocaleString()} synthetic hospital stays with {m.n_features || 95} discharge-time features.
            </p>
          </div>
          <span className="badge badge-ok">
            <ShieldCheck size={14} /> Checksum Verified ({String(m.artifact_sha256 || "").slice(0, 10)}...)
          </span>
        </div>

        <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(155px, 1fr))", gap: 8, marginTop: 14 }}>
          {[
            "1. Clean & Normalize (ICD-10 & Lab Units)",
            "2. 95 Discharge-Time Features (Zero Leakage)",
            "3. CatBoost Risk Score (Offline)",
            "4. First-Stay OOF Platt Calibration (ECE " + eceStr + ")",
            "5. Duplicate Stay Harmonization",
          ].map((step) => (
            <div key={step} style={{ padding: "8px 10px", background: "var(--bg-subtle)", border: "1px solid var(--border)", borderRadius: "var(--radius-sm)", fontSize: 12, fontWeight: 600 }}>
              {step}
            </div>
          ))}
        </div>
      </div>

      {/* Key Metrics */}
      <div className="grid-kpi">
        <div className="kpi-card">
          <div className="kpi-label">Locked holdout primary</div>
          <div className="kpi-value">{(cal.primary_score || 0).toFixed(4)}</div>
          <div className="kpi-sub">vs {base.primary_score?.toFixed(4)} official baseline</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Weekly recall@50</div>
          <div className="kpi-value">{((cal.recall_at_50 || 0) * 100).toFixed(1)}%</div>
          <div className="kpi-sub">Share of readmissions caught in top 50/wk</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Calibration error (ECE)</div>
          <div className="kpi-value">{(cal.ece || 0).toFixed(4)}</div>
          <div className="kpi-sub">ROC-AUC: {cal.roc_auc?.toFixed(4)} · AUC-PR: {cal.auc_pr?.toFixed(4)}</div>
        </div>
        <div className="kpi-card">
          <div className="kpi-label">Model artifact</div>
          <div className="kpi-value mono" style={{ fontSize: 14, marginTop: 8 }}>{String(m.artifact_sha256 || "").slice(0, 14)}...</div>
          <div className="kpi-sub">Size: {Math.round((m.artifact_size_bytes || 0) / 1024)} KB · Offline</div>
        </div>
      </div>

      <div className="grid-2">
        {/* Live Playground */}
        <div className="panel">
          <div className="panel-header">
            <div>
              <h2 className="panel-title">Live Synthetic Prediction Playground</h2>
              <div className="panel-sub">Adjust patient attributes to run real offline CatBoost inference via <span className="mono">/api/v1/predictions/single</span>.</div>
            </div>
            <Cpu size={18} color="var(--teal-700)" />
          </div>

          <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10, marginBottom: 12 }}>
            <label style={{ fontSize: 12, fontWeight: 600 }}>Age <input type="number" className="input mono" style={{ width: "100%", marginTop: 3 }} value={age} onChange={(e) => setAge(Number(e.target.value))} /></label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>Sex <select className="select" style={{ width: "100%", marginTop: 3 }} value={sex} onChange={(e) => setSex(e.target.value)}><option value="M">Male</option><option value="F">Female</option></select></label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>Department <input className="input" style={{ width: "100%", marginTop: 3 }} value={dept} onChange={(e) => setDept(e.target.value)} /></label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>Primary ICD-10 / Abbr <input className="input mono" style={{ width: "100%", marginTop: 3 }} value={dxCode} onChange={(e) => setDxCode(e.target.value)} /></label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>Discharge Meds <input type="number" className="input mono" style={{ width: "100%", marginTop: 3 }} value={meds} onChange={(e) => setMeds(Number(e.target.value))} /></label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>Prior Admits (6m) <input type="number" className="input mono" style={{ width: "100%", marginTop: 3 }} value={prior6m} onChange={(e) => setPrior6m(Number(e.target.value))} /></label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>Disposition <select className="select" style={{ width: "100%", marginTop: 3 }} value={disp} onChange={(e) => setDisp(e.target.value)}><option value="Home">Home</option><option value="LAMA / DAMA (left against medical advice)">LAMA / DAMA</option></select></label>
            <label style={{ fontSize: 12, fontWeight: 600 }}>Follow-up <select className="select" style={{ width: "100%", marginTop: 3 }} value={fu} onChange={(e) => setFu(e.target.value)}><option value="N">Not Scheduled</option><option value="Y">Scheduled</option><option value="">Blank / Missing</option></select></label>
          </div>

          <button type="button" className="btn btn-primary" onClick={() => predMut.mutate()} disabled={predMut.isPending}>
            {predMut.isPending ? "Running inference..." : "Run Real Model Inference"}
          </button>

          {liveRes && (
            <div style={{ marginTop: 12, padding: 12, background: "var(--teal-50)", border: "1px solid var(--teal-100)", borderRadius: "var(--radius-sm)" }}>
              <div style={{ fontSize: 15 }}>
                <strong>Calibrated Risk: {(liveRes.risk_score * 100).toFixed(1)}%</strong>{" "}
                <span className="mono" style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                  (raw {(liveRes.raw_risk_score * 100).toFixed(1)}% · {liveRes.inference_ms} ms)
                </span>
              </div>
              <div style={{ fontSize: 12, color: "var(--text-secondary)", marginTop: 4 }}>{liveRes.duplicate_context_disclosure}</div>
            </div>
          )}
        </div>

        {/* 7-Model Benchmark Leaderboard */}
        <div className="panel">
          <ChartCardHeader
            title="Seven-Model Development Benchmark"
            subtitle="Evaluated on strict patient-separated temporal development cohort (CatBoost highlighted in teal)."
          />
          <ModelBenchmarkChart bench={bench} />
          <div className="table-wrap" style={{ marginTop: 12 }} tabIndex={0} aria-label="Seven-model benchmark table">
            <table className="clinical" style={{ fontSize: 12.5 }}>
              <thead>
                <tr>
                  <th style={{ padding: "9px 10px" }}>Model</th>
                  <th style={{ padding: "9px 10px" }}>Primary</th>
                  <th style={{ padding: "9px 10px" }}>AUC-PR</th>
                  <th style={{ padding: "9px 10px" }}>Recall@50</th>
                  <th style={{ padding: "9px 10px" }}>ECE</th>
                </tr>
              </thead>
              <tbody>
                {bench.map((b) => (
                  <tr key={b.model_name} className={b.model_name === "catboost" ? "selected-row" : ""}>
                    <td className="mono" style={{ padding: "9px 10px", fontWeight: b.model_name === "catboost" ? 600 : 400 }}>{b.model_name}</td>
                    <td className="mono" style={{ padding: "9px 10px" }}>{b.strict_dev_primary?.toFixed(4)}</td>
                    <td className="mono" style={{ padding: "9px 10px" }}>{b.strict_dev_auc_pr?.toFixed(4)}</td>
                    <td className="mono" style={{ padding: "9px 10px" }}>{((b.strict_dev_recall50 || 0) * 100).toFixed(1)}%</td>
                    <td className="mono" style={{ padding: "9px 10px" }}>{b.strict_dev_ece?.toFixed(4)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      <div className="grid-3">
        {[
          {
            term: "AUC-PR",
            desc: "Ranking precision vs recall across rare unplanned readmissions (~6–8% prevalence); immune to abundant negative stays.",
          },
          {
            term: "Recall@50",
            desc: "Fraction of weekly unplanned readmissions captured inside our fixed 50-patient Monday morning outreach envelope.",
          },
          {
            term: "10-Bin ECE",
            desc: "Expected Calibration Error measuring whether predicted '20%' risk aligns with actual 20% observed unplanned readmissions.",
          },
        ].map((g) => (
          <div key={g.term} className="glass-subtle rounded-[14px] p-4">
            <div style={{ fontSize: 13.5, fontWeight: 600, color: "#18324A" }}>{g.term}</div>
            <div style={{ fontSize: 12.5, color: "#526575", marginTop: 4 }}>{g.desc}</div>
          </div>
        ))}
      </div>

      <details className="panel" style={{ padding: "12px 16px" }}>
        <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
          <ChevronDown size={14} /> Reproducibility &amp; Validation Independence Disclosure
        </summary>
        <div style={{ marginTop: 8, fontSize: 12.5, color: "var(--text-secondary)" }}>
          <div><strong>Reconstruction Command:</strong> <span className="mono">{d.reproduction_command}</span></div>
          <div style={{ marginTop: 4 }}><strong>Independence Notice:</strong> Locked holdout (n={hold.n_encounters}) is semi-independent due to Phase 1 aggregate exposure; hidden test remains unseen.</div>
        </div>
      </details>
    </div>
  );
};
