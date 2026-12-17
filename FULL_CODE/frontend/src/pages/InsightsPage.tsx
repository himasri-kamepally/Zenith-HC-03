import React, { useState } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Info, Sparkles, Scale, ChevronDown } from "lucide-react";
import { apiRequest, ApiError } from "../api/client";
import type { WeekSummary } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { ChartCardHeader, SubgroupComparisonChart, WeeklyTrendComposedChart } from "../components/LumeraCharts";

export const InsightsPage: React.FC<{ selectedWeek: string; initialTab?: "impact" | "fairness" }> = ({
  selectedWeek,
  initialTab = "impact",
}) => {
  const { hasPermission } = useAuth();
  const { pushToast } = useToast();
  const [tab, setTab] = useState<"impact" | "fairness">(initialTab);

  // Impact Simulator state
  const [periodMode, setPeriodMode] = useState<"all" | "week">("all");
  const [capacity, setCapacity] = useState(50);
  const [scenario, setScenario] = useState<"conservative" | "moderate" | "optimistic" | "custom">("moderate");
  const [contactProb, setContactProb] = useState(0.75);
  const [rrr, setRrr] = useState(0.18);
  const [impactResult, setImpactResult] = useState<any | null>(null);

  // Fairness state
  const [dim, setDim] = useState<"age_band" | "sex" | "payer_type">("age_band");

  const simMut = useMutation({
    mutationFn: () =>
      apiRequest<any>("/api/v1/impact/simulate", {
        method: "POST",
        body: JSON.stringify({
          discharge_week_start: periodMode === "week" ? selectedWeek : null,
          capacity,
          scenario,
          contact_success_prob: scenario === "custom" ? contactProb : null,
          relative_risk_reduction: scenario === "custom" ? rrr : null,
        }),
      }),
    onSuccess: (res) => setImpactResult(res),
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Simulation failed", "error"),
  });

  const fairQ = useQuery({
    queryKey: ["fairness"],
    queryFn: () => apiRequest<any>("/api/v1/fairness"),
  });

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
  });

  const hold = fairQ.data?.labeled_holdout_evaluation;
  const sub = hold?.subgroups_cal?.[dim] || {};
  const pol = hold?.policy_comparison || {};

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <div className="segmented" role="tablist" aria-label="Insights views">
        <button
          type="button"
          role="tab"
          aria-selected={tab === "impact"}
          className={`segmented-btn ${tab === "impact" ? "active" : ""}`}
          onClick={() => setTab("impact")}
        >
          <Sparkles size={14} /> Potential Impact Planner
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === "fairness"}
          className={`segmented-btn ${tab === "fairness" ? "active" : ""}`}
          onClick={() => setTab("fairness")}
        >
          <Scale size={14} /> Fairness &amp; Equity Check
        </button>
      </div>

      {tab === "impact" ? (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="banner banner-warn" style={{ marginBottom: 0 }}>
            <Info size={16} style={{ flexShrink: 0, marginTop: 2 }} />
            <div>
              <strong>Hypothetical Planning Estimate (Not Observed Outcomes):</strong> Because the hospital has not yet run a live clinical trial on these synthetic patients, this tool estimates how many readmissions <em>could</em> be prevented under explicit assumptions about contact success and intervention effectiveness.
            </div>
          </div>

          {!hasPermission("impact:run") ? (
            <div className="panel">Your current role does not include impact simulation permissions. Sign in as a Care Coordinator or Administrator to run custom scenarios.</div>
          ) : (
            <div className="panel">
              <div className="panel-header">
                <div>
                  <h2 className="panel-title">Scenario Assumptions</h2>
                  <div className="panel-sub">Test how changing weekly outreach capacity or contact success changes projected impact.</div>
                </div>
              </div>
              <div style={{ display: "flex", gap: 14, flexWrap: "wrap", alignItems: "flex-end" }}>
                <label style={{ fontSize: 12.5, fontWeight: 600 }}>
                  Time Window
                  <select className="select" style={{ display: "block", marginTop: 4 }} value={periodMode} onChange={(e) => setPeriodMode(e.target.value as any)}>
                    <option value="all">All 26 Test Weeks</option>
                    <option value="week">Selected Week ({selectedWeek})</option>
                  </select>
                </label>

                <label style={{ fontSize: 12.5, fontWeight: 600 }}>
                  Weekly Capacity
                  <input type="number" className="input mono" style={{ display: "block", width: 96, marginTop: 4 }} min={1} max={500} value={capacity} onChange={(e) => setCapacity(Number(e.target.value))} />
                </label>

                <label style={{ fontSize: 12.5, fontWeight: 600 }}>
                  Assumed Effectiveness Scenario
                  <select className="select" style={{ display: "block", marginTop: 4 }} value={scenario} onChange={(e) => setScenario(e.target.value as any)}>
                    <option value="conservative">Conservative (65% reached · 12% risk reduction)</option>
                    <option value="moderate">Moderate (75% reached · 18% risk reduction)</option>
                    <option value="optimistic">Optimistic (85% reached · 25% risk reduction)</option>
                    <option value="custom">Custom Assumptions</option>
                  </select>
                </label>

                {scenario === "custom" && (
                  <>
                    <label style={{ fontSize: 12.5, fontWeight: 600 }}>
                      Contact Rate (0–1)
                      <input type="number" step="0.05" min="0.05" max="1" className="input mono" style={{ display: "block", width: 95, marginTop: 4 }} value={contactProb} onChange={(e) => setContactProb(Number(e.target.value))} />
                    </label>
                    <label style={{ fontSize: 12.5, fontWeight: 600 }}>
                      Risk Reduction (0–1)
                      <input type="number" step="0.05" min="0.01" max="1" className="input mono" style={{ display: "block", width: 95, marginTop: 4 }} value={rrr} onChange={(e) => setRrr(Number(e.target.value))} />
                    </label>
                  </>
                )}

                <button type="button" className="btn btn-primary" onClick={() => simMut.mutate()} disabled={simMut.isPending}>
                  {simMut.isPending ? "Calculating..." : "Calculate Hypothetical Impact"}
                </button>
              </div>
            </div>
          )}

          {impactResult && (
            <div className="grid-kpi">
              <div className="kpi-card">
                <div className="kpi-label">Patients Prioritized</div>
                <div className="kpi-value">{impactResult.n_unique_patients_selected}</div>
                <div className="kpi-sub">Unique patients selected</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Patients Reached (Assumed)</div>
                <div className="kpi-value">{impactResult.expected_patients_reached}</div>
                <div className="kpi-sub">{Math.round(impactResult.assumed_contact_success_prob * 100)}% successful contact rate</div>
              </div>
              <div className="kpi-card">
                <div className="kpi-label">Expected Readmissions (Without Outreach)</div>
                <div className="kpi-value">{impactResult.sum_calibrated_risk_expected_events}</div>
                <div className="kpi-sub">Sum of calibrated risk probabilities</div>
              </div>
              <div className="kpi-card" style={{ borderColor: "var(--teal-600)", background: "var(--teal-50)" }}>
                <div className="kpi-label" style={{ color: "var(--teal-700)" }}>Readmissions Potentially Averted</div>
                <div className="kpi-value" style={{ color: "var(--teal-700)" }}>{impactResult.estimated_readmissions_averted}</div>
                <div className="kpi-sub">Hypothetical scenario estimate</div>
              </div>
            </div>
          )}
        </div>
      ) : fairQ.isLoading ? (
        <div className="panel">Loading fairness &amp; equity check...</div>
      ) : !hold ? (
        <div className="banner banner-danger">Unable to load fairness metrics.</div>
      ) : (
        <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="panel">
            <h2 className="panel-title">What This Equity Check Shows</h2>
            <p style={{ margin: "6px 0 0", fontSize: 13, color: "var(--text-secondary)" }}>
              We check whether the prediction model behaves consistently across patient age groups, sex, and insurance/payer types.
              <strong> Calibration Error</strong> tells us how closely predicted risk matches actual readmissions (closer to 0% is better).
              <strong> Call-List Share</strong> shows what portion of the 50 weekly outreach slots each group receives.
              <strong> Share of Readmissions Reached</strong> shows how many patients who actually needed help were included in the weekly top 50.
            </p>
          </div>

          <div className="panel" style={{ display: "flex", gap: 8, alignItems: "center", flexWrap: "wrap" }}>
            <strong style={{ fontSize: 13 }}>Compare Groups By:</strong>
            {[
              { id: "age_band", label: "Age Band" },
              { id: "sex", label: "Sex" },
              { id: "payer_type", label: "Payer / Insurance" },
            ].map((opt) => (
              <button
                key={opt.id}
                type="button"
                className={`btn btn-sm ${dim === opt.id ? "btn-primary" : ""}`}
                onClick={() => setDim(opt.id as any)}
              >
                {opt.label}
              </button>
            ))}
          </div>

          <div className="panel">
            <ChartCardHeader
              title="26-Week Cohort Volume vs. Mean Calibrated Risk"
              subtitle="Dual-axis longitudinal stability across test cohort weeks (discharged volume vs average predicted risk)."
            />
            <WeeklyTrendComposedChart weeks={weeksQ.data?.weeks || []} />
          </div>

          <div className="panel">
            <ChartCardHeader
              title={`Subgroup Calibration Audit (${dim})`}
              subtitle="Observed 30-day unplanned readmission rate vs mean calibrated prediction with subgroup mean reference line."
            />
            <SubgroupComparisonChart subgroups={sub} />
          </div>

          <div className="table-wrap" tabIndex={0} aria-label="Fairness subgroup metrics table">
            <table className="clinical">
              <thead>
                <tr>
                  <th>Patient Group</th>
                  <th>Patients Evaluated</th>
                  <th>Actual Readmission Rate</th>
                  <th>Predicted Average Risk</th>
                  <th>Calibration Error (Lower = Better)</th>
                  <th>Share of Readmissions Reached</th>
                  <th>Share of Weekly Call List</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(sub).map(([grp, m]: [string, any]) => (
                  <tr key={grp}>
                    <td><strong>{grp}</strong></td>
                    <td className="num">{m.n} ({m.n_unplanned} readmitted)</td>
                    <td className="num">{(m.observed_rate * 100).toFixed(1)}%</td>
                    <td className="num">{(m.mean_predicted * 100).toFixed(1)}%</td>
                    <td className="num">
                      <span className={`badge ${m.ece <= 0.05 ? "badge-ok" : "badge-warn"}`}>
                        {(m.ece * 100).toFixed(2)}%
                      </span>
                    </td>
                    <td className="num">{(m.recall_at_50_pooled * 100).toFixed(1)}%</td>
                    <td className="num">{(m.share_of_call_list * 100).toFixed(1)}%</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <details className="panel" style={{ padding: "12px 16px" }}>
            <summary style={{ cursor: "pointer", fontWeight: 600, fontSize: 13, display: "flex", alignItems: "center", gap: 6 }}>
              <ChevronDown size={14} /> Technical Methodology &amp; Counterfactual Age-Floor Policy Check
            </summary>
            <div style={{ marginTop: 10, fontSize: 12.5, color: "var(--text-secondary)" }}>
              <p style={{ marginTop: 0 }}>
                Evaluated on the semi-independent locked holdout (<span className="mono">{hold.cohort}</span>, n={hold.n_encounters}). Official risk probabilities are never altered to force equal selection rates.
                Testing a counterfactual rule reserving 5 slots/week for patients aged &lt;40 increased their call-list share from 7.1% to 10.6%, while their subgroup recall remained unchanged (26.8%) because the added younger patients did not experience readmission.
              </p>
              <div className="panel">
            <ChartCardHeader
              title="26-Week Cohort Volume vs. Mean Calibrated Risk"
              subtitle="Dual-axis longitudinal stability across test cohort weeks (discharged volume vs average predicted risk)."
            />
            <WeeklyTrendComposedChart weeks={weeksQ.data?.weeks || []} />
          </div>

          <div className="panel">
            <ChartCardHeader
              title={`Subgroup Calibration Audit (${dim})`}
              subtitle="Observed 30-day unplanned readmission rate vs mean calibrated prediction with subgroup mean reference line."
            />
            <SubgroupComparisonChart subgroups={sub} />
          </div>

          <div className="table-wrap" tabIndex={0} aria-label="Fairness subgroup metrics table">
                <table className="clinical">
                  <thead>
                    <tr>
                      <th>Age Band</th>
                      <th>Official Top-50 Recall</th>
                      <th>Floor-5 (&lt;40) Recall</th>
                      <th>Official Call Share</th>
                      <th>Floor-5 Call Share</th>
                    </tr>
                  </thead>
                  <tbody>
                    {Object.entries(pol).map(([b, p]: [string, any]) => (
                      <tr key={b}>
                        <td><strong>{b}</strong></td>
                        <td className="mono">{(p.official_recall50 * 100).toFixed(1)}%</td>
                        <td className="mono">{(p.floor5_u40_recall50 * 100).toFixed(1)}%</td>
                        <td className="mono">{(p.official_share * 100).toFixed(1)}%</td>
                        <td className="mono">{(p.floor5_u40_share * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </details>
        </div>
      )}
    </div>
  );
};
