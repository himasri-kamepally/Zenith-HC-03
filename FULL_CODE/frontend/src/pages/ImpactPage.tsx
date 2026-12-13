import React, { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { apiRequest, ApiError } from "../api/client";
import { useToast } from "../context/ToastContext";

export const ImpactPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const { pushToast } = useToast();
  const [periodMode, setPeriodMode] = useState<"all" | "week">("all");
  const [capacity, setCapacity] = useState(50);
  const [scenario, setScenario] = useState<"conservative" | "moderate" | "optimistic" | "custom">("moderate");
  const [contactProb, setContactProb] = useState(0.75);
  const [rrr, setRrr] = useState(0.18);
  const [result, setResult] = useState<any | null>(null);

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
    onSuccess: (res) => setResult(res),
    onError: (err) => pushToast(err instanceof ApiError ? err.detail : "Simulation failed", "error"),
  });

  return (
    <div>
      <div className="banner banner-warn">
        <span>
          Hypothetical Scenario Arithmetic Only: Estimates are calculated live from calibrated predictions and assumed contact/effectiveness parameters — never observed clinical outcomes.
        </span>
      </div>

      <div className="panel" style={{ marginBottom: 14 }}>
        <div className="panel-header">
          <h2 className="panel-title">Scenario Parameters</h2>
        </div>
        <div style={{ display: "flex", gap: 12, flexWrap: "wrap", alignItems: "flex-end" }}>
          <div>
            <label htmlFor="imp-period" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 3 }}>Period</label>
            <select id="imp-period" className="select" value={periodMode} onChange={(e) => setPeriodMode(e.target.value as any)}>
              <option value="all">All 26 Test Weeks</option>
              <option value="week">Selected Week ({selectedWeek})</option>
            </select>
          </div>
          <div>
            <label htmlFor="imp-cap" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 3 }}>Weekly Capacity</label>
            <input id="imp-cap" type="number" min={1} max={500} className="input mono" style={{ width: 90 }} value={capacity} onChange={(e) => setCapacity(Number(e.target.value) || 50)} />
          </div>
          <div>
            <label htmlFor="imp-scen" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 3 }}>Scenario</label>
            <select id="imp-scen" className="select" value={scenario} onChange={(e) => setScenario(e.target.value as any)}>
              <option value="conservative">Conservative (65% reach, 12% RRR)</option>
              <option value="moderate">Moderate (75% reach, 18% RRR)</option>
              <option value="optimistic">Optimistic (85% reach, 25% RRR)</option>
              <option value="custom">Custom Assumptions</option>
            </select>
          </div>
          {scenario === "custom" && (
            <>
              <div>
                <label htmlFor="imp-cp" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 3 }}>Contact Prob (0–1)</label>
                <input id="imp-cp" type="number" step="0.05" min={0.05} max={1} className="input mono" style={{ width: 90 }} value={contactProb} onChange={(e) => setContactProb(Number(e.target.value))} />
              </div>
              <div>
                <label htmlFor="imp-rrr" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 3 }}>RRR (0–1)</label>
                <input id="imp-rrr" type="number" step="0.01" min={0.01} max={1} className="input mono" style={{ width: 90 }} value={rrr} onChange={(e) => setRrr(Number(e.target.value))} />
              </div>
            </>
          )}
          <button type="button" className="btn btn-primary" onClick={() => simMut.mutate()} disabled={simMut.isPending}>
            {simMut.isPending ? "Calculating..." : "Run Impact Simulation"}
          </button>
        </div>
      </div>

      {result && (
        <div className="panel">
          <div className="grid-kpi">
            <div className="kpi-card">
              <div className="kpi-label">Selected Unique Patients</div>
              <div className="kpi-value">{result.n_unique_patients_selected}</div>
              <div className="kpi-sub">Period: {result.period}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Sum Calibrated Risk</div>
              <div className="kpi-value">{result.sum_calibrated_risk_expected_events}</div>
              <div className="kpi-sub">Expected unplanned readmissions</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Est. Patients Reached</div>
              <div className="kpi-value">{result.expected_patients_reached}</div>
              <div className="kpi-sub">Reach: {(result.assumed_contact_success_prob * 100).toFixed(0)}%</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-label">Est. Readmissions Averted</div>
              <div className="kpi-value" style={{ color: "var(--teal-700)" }}>{result.estimated_readmissions_averted}</div>
              <div className="kpi-sub">Weekly avg: {result.weekly_avg_averted} / wk</div>
            </div>
          </div>
          <div style={{ fontSize: 12, color: "var(--text-secondary)" }}>
            <strong>Formula:</strong> <span className="mono">{result.formula}</span>
          </div>
          <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 4 }}>{result.note}</div>
        </div>
      )}
    </div>
  );
};
