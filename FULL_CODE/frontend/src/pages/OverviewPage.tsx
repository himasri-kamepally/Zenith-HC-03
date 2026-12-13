import React from "react";
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "react-router-dom";
import { ArrowRight, CheckCircle2, AlertTriangle, Users, HeartHandshake, Sparkles } from "lucide-react";
import { apiRequest } from "../api/client";
import type { DashboardResponse } from "../api/types";
import { SimpleBars } from "../components/SimpleBars";
import { SpotlightCard, CountUp, BlurReveal } from "../components/reactbits/MotionPrimitives";

export const OverviewPage: React.FC<{ selectedWeek: string }> = ({ selectedWeek }) => {
  const navigate = useNavigate();
  const dashQ = useQuery({
    queryKey: ["dashboard", selectedWeek],
    queryFn: () => apiRequest<DashboardResponse>(`/api/v1/dashboard?week=${encodeURIComponent(selectedWeek)}`),
  });

  if (dashQ.isLoading) return <div className="panel">Preparing your weekly care plan...</div>;
  if (dashQ.isError || !dashQ.data) return <div className="banner banner-danger">Unable to load weekly hospital summary.</div>;

  const d = dashQ.data;
  const sw = d.staff_workload || {};
  const uniqueAssigned = Object.values(sw).reduce((acc: number, v: any) => acc + (v?.unique_patients ?? 0), 0);

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
      {/* Hero Guided Care Plan */}
      <BlurReveal>
        <SpotlightCard
          className="panel"
          style={{
            padding: "22px 24px",
            borderLeft: "4px solid var(--teal-600)",
          }}
        >
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 20, flexWrap: "wrap" }}>
            <div style={{ maxWidth: 680 }}>
              <div style={{ fontSize: 12, fontWeight: 700, color: "var(--teal-700)", letterSpacing: "0.04em", textTransform: "uppercase" }}>
                Weekly Care Plan · Week of {d.selected_week}
              </div>
              <h2 style={{ margin: "6px 0 8px", fontSize: 22, fontWeight: 700, lineHeight: 1.25 }}>
                <CountUp to={d.weekly_patient_volume} /> patients were discharged this week. Our team can reach <CountUp to={d.weekly_outreach_capacity} />.
              </h2>
              <p style={{ margin: 0, fontSize: 13.5, color: "var(--text-secondary)" }}>
                {d.selected_patient_count > 0 ? (
                  <>
                    <strong>{d.selected_patient_count} priority patients</strong> are currently queued for Monday outreach
                    {d.pending_escalations > 0 && (
                      <> — including <strong>{d.pending_escalations}</strong> flagged for clinician safety review</>
                    )}.
                  </>
                ) : (
                  <>No outreach list has been generated for this week yet. Review and generate this week’s 50-patient priority list to get started.</>
                )}
              </p>
            </div>

            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              <button type="button" className="btn btn-primary" style={{ padding: "10px 18px" }} onClick={() => navigate("/priority-patients")}>
                Review Priority Patients <ArrowRight size={15} />
              </button>
              <button type="button" className="btn" onClick={() => navigate("/care-journey")}>
                Open Care Journey
              </button>
            </div>
          </div>
        </SpotlightCard>
      </BlurReveal>

      {/* 3-Step Coordinator Checklist */}
      <section className="grid-3">
        <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 10 }}>
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--teal-700)", fontWeight: 700, fontSize: 13 }}>
              <Users size={16} /> Step 1 · Select Outreach List
            </div>
            <div style={{ fontSize: 22, fontWeight: 700, marginTop: 8 }} className="num">
              <CountUp to={d.selected_patient_count} /> / {d.weekly_outreach_capacity} patients
            </div>
            <p style={{ margin: "4px 0 0", fontSize: 12.5, color: "var(--text-secondary)" }}>
              Duplicate hospital registrations are automatically grouped so no outreach call slot is wasted.
            </p>
          </div>
          <button type="button" className="btn btn-sm" style={{ marginTop: 10 }} onClick={() => navigate("/priority-patients")}>
            Go to Priority Patients
          </button>
        </SpotlightCard>

        <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 10 }} spotlightColor="rgba(180, 83, 9, 0.08)">
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--warn-700)", fontWeight: 700, fontSize: 13 }}>
              <AlertTriangle size={16} /> Step 2 · Clinician Review &amp; Safety
            </div>
            <div style={{ fontSize: 22, fontWeight: 700, marginTop: 8 }} className="num">
              <CountUp to={d.pending_review_interventions} /> awaiting review
            </div>
            <p style={{ margin: "4px 0 0", fontSize: 12.5, color: "var(--text-secondary)" }}>
              {d.pending_escalations} patient(s) have safety escalation flags requiring doctor or reviewer sign-off.
            </p>
          </div>
          <button type="button" className="btn btn-sm" style={{ marginTop: 10 }} onClick={() => navigate("/care-journey")}>
            Review Recommendations
          </button>
        </SpotlightCard>

        <SpotlightCard className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 10 }} spotlightColor="rgba(4, 120, 87, 0.08)">
          <div>
            <div style={{ display: "flex", alignItems: "center", gap: 8, color: "var(--ok-700)", fontWeight: 700, fontSize: 13 }}>
              <HeartHandshake size={16} /> Step 3 · Team Outreach Progress
            </div>
            <div style={{ fontSize: 22, fontWeight: 700, marginTop: 8 }} className="num">
              <CountUp to={d.completed_simulated_interventions} /> completed · <CountUp to={d.simulated_contact_attempts} /> contacted
            </div>
            <p style={{ margin: "4px 0 0", fontSize: 12.5, color: "var(--text-secondary)" }}>
              {uniqueAssigned} unique patients assigned across Nurse-1, Nurse-2, and Pharmacist-1 (simulated prototype workflow).
            </p>
          </div>
          <button type="button" className="btn btn-sm" style={{ marginTop: 10 }} onClick={() => navigate("/team-workload")}>
            View Team Workload
          </button>
        </SpotlightCard>
      </section>

      {/* Where our team can make the greatest difference */}
      <section className="grid-2">
        <div className="panel">
          <div className="panel-header">
            <div>
              <h3 className="panel-title">Where Our Team Can Help Most</h3>
              <div className="panel-sub">Top recommended care actions for patients discharged in {d.selected_week}</div>
            </div>
          </div>
          <SimpleBars
            items={(d.intervention_distribution || []).slice(0, 6).map((x) => ({
              label: x.category,
              value: x.cnt,
              hint: `${x.cnt} patients`,
            }))}
          />
        </div>

        <div className="panel" style={{ display: "flex", flexDirection: "column", justifyContent: "space-between", gap: 14 }}>
          <div>
            <div className="panel-header">
              <div>
                <h3 className="panel-title">Potential Weekly Impact (Planning Estimate)</h3>
                <div className="panel-sub">Based on prioritizing the highest-risk patients within our {d.weekly_outreach_capacity}-patient limit</div>
              </div>
              <span className="badge badge-neutral">Hypothetical</span>
            </div>

            <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 12, marginTop: 8 }}>
              <div style={{ padding: "12px 14px", background: "var(--bg-subtle)", borderRadius: "var(--radius-sm)", border: "1px solid var(--border)" }}>
                <div style={{ fontSize: 11.5, color: "var(--text-muted)", fontWeight: 600 }}>Expected Unplanned Readmissions (if no outreach)</div>
                <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4 }} className="num">
                  {d.expected_readmissions_among_selected_predicted}
                </div>
              </div>
              <div style={{ padding: "12px 14px", background: "var(--teal-50)", borderRadius: "var(--radius-sm)", border: "1px solid var(--teal-100)" }}>
                <div style={{ fontSize: 11.5, color: "var(--teal-700)", fontWeight: 600 }}>Potentially Averted (Moderate Scenario)</div>
                <div style={{ fontSize: 22, fontWeight: 700, marginTop: 4, color: "var(--teal-700)" }} className="num">
                  {d.scenario_moderate_readmissions_averted_estimate}
                </div>
              </div>
            </div>
          </div>

          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 10, flexWrap: "wrap", paddingTop: 10, borderTop: "1px solid var(--border)" }}>
            <span style={{ fontSize: 12, color: "var(--text-muted)", display: "inline-flex", alignItems: "center", gap: 6 }}>
              <Sparkles size={14} /> Estimates assume 75% successful contact and 18% relative risk reduction.
            </span>
            <button type="button" className="btn btn-sm" onClick={() => navigate("/insights")}>
              Explore Insights
            </button>
          </div>
        </div>
      </section>

      <div style={{ fontSize: 12, color: "var(--text-muted)", display: "flex", alignItems: "center", gap: 6 }}>
        <CheckCircle2 size={14} /> {d.data_distinction_notice}
      </div>
    </div>
  );
};
