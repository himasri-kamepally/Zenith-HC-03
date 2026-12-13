import React, { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ArrowRight, CheckCircle2, AlertTriangle, Users, HeartHandshake, Sparkles } from "lucide-react";
import { apiRequest } from "../api/client";
import type { DashboardResponse, PatientListItem } from "../api/types";
import { SimpleBars } from "../components/SimpleBars";
import { SpotlightCard, CountUp, BlurReveal } from "../components/reactbits/MotionPrimitives";
import { CapacityRing, RiskSpectrumBar } from "../components/VisualWidgets";
import { PatientIntelligenceDrawer } from "../components/PatientIntelligenceDrawer";

export const OverviewPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const navigate = useNavigate();
  const [selectedEnc, setSelectedEnc] = useState<string | null>(null);

  const dashQ = useQuery({
    queryKey: ["dashboard", selectedWeek],
    queryFn: () => apiRequest<DashboardResponse>(`/api/v1/dashboard?week=${encodeURIComponent(selectedWeek)}`),
  });

  const topPtsQ = useQuery({
    queryKey: ["home-top5", selectedWeek],
    queryFn: () =>
      apiRequest<{ items: PatientListItem[] }>(
        `/api/v1/patients?week=${encodeURIComponent(selectedWeek)}&page=1&page_size=5&sort_desc=true`
      ),
  });

  if (dashQ.isLoading) return <div className="panel">Preparing your weekly care plan...</div>;
  if (dashQ.isError || !dashQ.data) return <div className="banner banner-danger">Unable to load weekly hospital summary.</div>;

  const d = dashQ.data;
  const sw = d.staff_workload || {};
  const uniqueAssigned = Object.values(sw).reduce((acc: number, v: any) => acc + (v?.unique_patients ?? 0), 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 20 }}>
      {/* Hero Guided Care Plan + Capacity Ring */}
      <BlurReveal>
        <SpotlightCard
          className="panel"
          style={{
            padding: "26px 28px",
            background: "linear-gradient(135deg, #ffffff 0%, #faf9f5 100%)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 24, flexWrap: "wrap" }}>
            <div style={{ maxWidth: 620 }}>
              <div style={{ display: "inline-flex", alignItems: "center", gap: 6, padding: "4px 10px", borderRadius: 999, background: "var(--accent-soft)", color: "var(--accent)", fontSize: 11.5, fontWeight: 700, letterSpacing: "0.03em" }}>
                WEEKLY CARE PLAN · {d.selected_week}
              </div>
              <h2 style={{ margin: "10px 0 8px", fontSize: 25, fontWeight: 700, lineHeight: 1.2, letterSpacing: "-0.025em" }}>
                <CountUp to={d.weekly_patient_volume} /> patients discharged. Focus on the <CountUp to={d.weekly_outreach_capacity} /> who need us most.
              </h2>
              <p style={{ margin: "0 0 18px", fontSize: 14, color: "var(--ink-secondary)" }}>
                {d.selected_patient_count > 0 ? (
                  <>
                    <strong>{d.selected_patient_count} priority patients</strong> are queued for Monday outreach — including{" "}
                    <strong>{d.pending_escalations}</strong> flagged for clinician safety review.
                  </>
                ) : (
                  <>No outreach list built for this week yet. Generate your 50-patient priority list in one click.</>
                )}
              </p>
              <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
                <button type="button" className="btn btn-primary" style={{ padding: "10px 20px" }} onClick={() => navigate("/priority-patients")}>
                  Review Priority Patients <ArrowRight size={15} />
                </button>
                <button type="button" className="btn" onClick={() => navigate("/care-journey")}>
                  Open Care Journey
                </button>
              </div>
            </div>

            <div style={{ padding: "14px 20px", borderRadius: 14, background: "rgba(255,255,255,0.88)", border: "1px solid var(--hairline)" }}>
              <CapacityRing selected={d.selected_patient_count} capacity={d.weekly_outreach_capacity} />
            </div>
          </div>
        </SpotlightCard>
      </BlurReveal>

      {/* 3-Step Guided Care Flow (Nested Process Frame) */}
      <section className="process-frame">
        <div className="process-grid">
        <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 12 }}>
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 8, color: "var(--accent)", fontWeight: 700, fontSize: 13 }}>
                <span style={{ width: 26, height: 26, borderRadius: 8, background: "var(--accent-soft)", display: "grid", placeItems: "center" }}>
                  <Users size={14} />
                </span>
                Step 01 · Prioritize
              </span>
              <span className="badge badge-ok">Ready</span>
            </div>
            <div style={{ fontSize: 24, fontWeight: 700, marginTop: 12, letterSpacing: "-0.02em" }} className="num">
              <CountUp to={d.selected_patient_count} /> / {d.weekly_outreach_capacity}
            </div>
            <p style={{ margin: "4px 0 0", fontSize: 12.5, color: "var(--ink-secondary)" }}>
              Duplicate registrations are grouped automatically so every outreach slot reaches a unique patient.
            </p>
          </div>
          <button type="button" className="btn btn-sm" style={{ marginTop: 8, alignSelf: "flex-start" }} onClick={() => navigate("/priority-patients")}>
            Open List <ArrowRight size={13} />
          </button>
        </SpotlightCard>

        <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 12 }} spotlightColor="rgba(146, 64, 14, 0.08)">
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 8, color: "var(--warn)", fontWeight: 700, fontSize: 13 }}>
                <span style={{ width: 26, height: 26, borderRadius: 8, background: "var(--warn-bg)", display: "grid", placeItems: "center" }}>
                  <AlertTriangle size={14} />
                </span>
                Step 02 · Review &amp; Safety
              </span>
              <span className="badge badge-warn">{d.pending_escalations} Urgent</span>
            </div>
            <div style={{ fontSize: 24, fontWeight: 700, marginTop: 12, letterSpacing: "-0.02em" }} className="num">
              <CountUp to={d.pending_review_interventions} /> pending
            </div>
            <p style={{ margin: "4px 0 0", fontSize: 12.5, color: "var(--ink-secondary)" }}>
              Clinical recommendations and safety escalations waiting for doctor or reviewer sign-off.
            </p>
          </div>
          <button type="button" className="btn btn-sm" style={{ marginTop: 8, alignSelf: "flex-start" }} onClick={() => navigate("/care-journey")}>
            Review Queue <ArrowRight size={13} />
          </button>
        </SpotlightCard>

        <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 12 }} spotlightColor="rgba(4, 120, 87, 0.08)">
          <div>
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
              <span style={{ display: "inline-flex", alignItems: "center", gap: 8, color: "var(--ok)", fontWeight: 700, fontSize: 13 }}>
                <span style={{ width: 26, height: 26, borderRadius: 8, background: "var(--ok-bg)", display: "grid", placeItems: "center" }}>
                  <HeartHandshake size={14} />
                </span>
                Step 03 · Team Outreach
              </span>
              <span className="badge badge-neutral">Simulated</span>
            </div>
            <div style={{ fontSize: 24, fontWeight: 700, marginTop: 12, letterSpacing: "-0.02em" }} className="num">
              <CountUp to={d.completed_simulated_interventions} /> done · <CountUp to={d.simulated_contact_attempts} /> called
            </div>
            <p style={{ margin: "4px 0 0", fontSize: 12.5, color: "var(--ink-secondary)" }}>
              {uniqueAssigned} unique patients assigned across Nurse-1, Nurse-2, and Pharmacist-1.
            </p>
          </div>
          <button type="button" className="btn btn-sm" style={{ marginTop: 8, alignSelf: "flex-start" }} onClick={() => navigate("/team-workload")}>
            View Team <ArrowRight size={13} />
          </button>
        </SpotlightCard>
        </div>
      </section>

      {/* Immediate Useful Preview: Top 5 Patients + Visual Distributions */}
      <section className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">Highest-Risk Discharges This Week</h3>
              <div className="panel-sub">Click any patient to open their full care story and recommended actions</div>
            </div>
            <button type="button" className="btn btn-sm" onClick={() => navigate("/priority-patients")}>
              View All 50
            </button>
          </div>

          <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
            {(topPtsQ.data?.items || []).map((pt, idx) => (
              <button
                key={pt.encounter_id}
                type="button"
                onClick={() => setSelectedEnc(pt.encounter_id)}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  gap: 12,
                  padding: "11px 14px",
                  borderRadius: 11,
                  border: "1px solid var(--hairline)",
                  background: "var(--apple-surface-subtle)",
                  cursor: "pointer",
                  textAlign: "left",
                  width: "100%",
                }}
              >
                <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
                  <span className="mono" style={{ fontWeight: 700, color: "var(--ink-muted)", fontSize: 12 }}>#{idx + 1}</span>
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 13.5, color: "var(--ink-primary)" }}>
                      <span className="mono">{pt.encounter_id}</span> · {pt.age}y {pt.sex} · {pt.department}
                    </div>
                    <div style={{ fontSize: 12, color: "var(--ink-secondary)", marginTop: 2 }}>
                      {pt.primary_intervention} · Dx <span className="mono">{pt.primary_dx_norm}</span>
                    </div>
                  </div>
                </div>
                <span className={`badge ${pt.calibrated_risk_score >= 0.2 ? "badge-danger" : "badge-warn"} mono`}>
                  {(pt.calibrated_risk_score * 100).toFixed(1)}%
                </span>
              </button>
            ))}
          </div>
        </div>

        <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
          <div className="panel">
            <div className="panel-header">
              <div>
                <h3 className="panel-title">Week Risk Spectrum ({d.weekly_encounter_volume} Discharges)</h3>
                <div className="panel-sub">Distribution of calibrated 30-day readmission risk</div>
              </div>
            </div>
            <RiskSpectrumBar bins={d.risk_distribution || []} />
          </div>

          <div className="panel">
            <div className="panel-header">
              <div>
                <h3 className="panel-title">Where Our Team Can Help Most</h3>
                <div className="panel-sub">Top recommended actions &amp; hypothetical moderate impact</div>
              </div>
              <span className="badge badge-teal">
                <Sparkles size={12} /> ~{d.scenario_moderate_readmissions_averted_estimate} averted (est.)
              </span>
            </div>
            <SimpleBars
              items={(d.intervention_distribution || []).slice(0, 5).map((x) => ({
                label: x.category,
                value: x.cnt,
                hint: `${x.cnt}`,
              }))}
            />
          </div>
        </div>
      </section>

      <div style={{ fontSize: 12, color: "var(--ink-muted)", display: "flex", alignItems: "center", gap: 6 }}>
        <CheckCircle2 size={14} /> {d.data_distinction_notice}
      </div>

      <PatientIntelligenceDrawer encounterId={selectedEnc} onClose={() => setSelectedEnc(null)} />
    </div>
  );
};
