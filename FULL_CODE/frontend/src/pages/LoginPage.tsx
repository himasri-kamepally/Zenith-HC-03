import React, { useState } from "react";
import { ShieldCheck, ArrowRight, HeartPulse, Sparkles, Users, Activity } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";
import { SpotlightCard, BlurReveal } from "../components/reactbits/MotionPrimitives";
import { BrandLogo, CapacityRing } from "../components/VisualWidgets";

const DEMO_ROLES = [
  { username: "coordinator", label: "Maya — Care Coordinator", desc: "Builds weekly outreach lists, assigns staff, and plans capacity" },
  { username: "nurse1", label: "Nurse Priya — Ward Nurse", desc: "Reviews patient summaries and logs outreach calls" },
  { username: "pharmacist1", label: "Dr. Arjun — Pharmacist", desc: "Reviews medication reconciliation and polypharmacy risks" },
  { username: "reviewer", label: "Dr. Rao — Clinical Reviewer", desc: "Approves Monday call lists and audits care decisions" },
  { username: "admin", label: "System Administrator", desc: "Adjusts hospital capacity, staff availability, and audit logs" },
];

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const [username, setUsername] = useState("coordinator");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(username, "");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Sign-in failed. Verify the backend is running.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        background:
          "radial-gradient(circle at 15% 12%, rgba(11, 110, 114, 0.08), transparent 42%), radial-gradient(circle at 88% 84%, rgba(212, 205, 194, 0.42), transparent 48%), #f5f3ee",
        color: "var(--ink-primary)",
      }}
    >
      {/* Clean Editorial Top Nav */}
      <header
        style={{
          maxWidth: 1180,
          margin: "0 auto",
          padding: "20px 28px",
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 16,
          flexWrap: "wrap",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 11 }}>
          <BrandLogo />
          <div>
            <div style={{ fontWeight: 700, fontSize: 15, letterSpacing: "-0.015em" }}>Chandrapuri District Hospital</div>
            <div style={{ fontSize: 11.5, color: "var(--ink-muted)" }}>HC-03 · 30-Day Readmission Care Coordination</div>
          </div>
        </div>
        <span className="badge badge-neutral">
          <ShieldCheck size={13} /> Offline Prototype · Synthetic Data Only
        </span>
      </header>

      {/* Main Split Hero */}
      <main style={{ maxWidth: 1180, margin: "0 auto", padding: "18px 28px 52px" }}>
        <div
          style={{
            display: "grid",
            gridTemplateColumns: "repeat(auto-fit, minmax(340px, 1fr))",
            gap: 28,
            alignItems: "center",
          }}
        >
          {/* Left Editorial Column + Role Entry */}
          <BlurReveal>
            <div>
              <div
                style={{
                  display: "inline-flex",
                  alignItems: "center",
                  gap: 6,
                  padding: "4px 11px",
                  borderRadius: 999,
                  background: "var(--accent-soft)",
                  color: "var(--accent)",
                  fontSize: 12,
                  fontWeight: 600,
                }}
              >
                <HeartPulse size={13} /> Resource-Constrained Clinical Triage
              </div>

              <h1
                style={{
                  margin: "14px 0 12px",
                  fontSize: "clamp(30px, 4vw, 42px)",
                  fontWeight: 700,
                  lineHeight: 1.12,
                  letterSpacing: "-0.03em",
                }}
              >
                Every Monday morning, 50 patients matter most.
              </h1>

              <p style={{ margin: "0 0 22px", fontSize: 15.5, color: "var(--ink-secondary)", lineHeight: 1.6, maxWidth: 540 }}>
                Our two nurses and one pharmacist can only reach 50 discharged patients each week. HC-03 turns calibrated readmission risk into a clear, clinician-reviewed weekly call list.
              </p>

              {/* Inline Role Entry Card */}
              <SpotlightCard className="panel" style={{ padding: "20px 22px", maxWidth: 460 }}>
                {error && (
                  <div className="banner banner-danger" role="alert" style={{ marginBottom: 12 }}>
                    {error}
                  </div>
                )}

                <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 13 }}>
                  <div>
                    <label htmlFor="login-user" style={{ display: "block", fontSize: 12.5, fontWeight: 600, marginBottom: 6 }}>
                      Enter Workbench as Role
                    </label>
                    <select
                      id="login-user"
                      className="select"
                      style={{ width: "100%" }}
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                    >
                      {DEMO_ROLES.map((r) => (
                        <option key={r.username} value={r.username}>
                          {r.label}
                        </option>
                      ))}
                    </select>
                    <div style={{ fontSize: 12, color: "var(--ink-muted)", marginTop: 5 }}>
                      {DEMO_ROLES.find((r) => r.username === username)?.desc}
                    </div>
                  </div>

                  <button type="submit" className="btn btn-primary" disabled={loading} style={{ justifyContent: "center", padding: "11px 18px", fontSize: 14 }}>
                    {loading ? "Opening Workbench..." : "Open Care Workbench"} <ArrowRight size={15} />
                  </button>
                </form>
              </SpotlightCard>

              <p style={{ margin: "12px 0 0", fontSize: 12, color: "var(--ink-muted)", maxWidth: 460 }}>
                Operates exclusively on official synthetic hospital records. Clinical recommendations always require human review.
              </p>
            </div>
          </BlurReveal>

          {/* Right Nested Architectural Visual Preview */}
          <BlurReveal delayMs={80}>
            <div className="process-frame" style={{ padding: 14 }}>
              <div className="panel" style={{ padding: "22px 24px", display: "flex", flexDirection: "column", gap: 16 }}>
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", flexWrap: "wrap", gap: 12 }}>
                  <div>
                    <div style={{ fontSize: 11, fontWeight: 700, color: "var(--accent)", letterSpacing: "0.04em" }}>
                      MONDAY WORKBENCH PREVIEW
                    </div>
                    <div style={{ fontSize: 17, fontWeight: 700, marginTop: 2 }}>Week of 2025-11-24</div>
                  </div>
                  <span className="badge badge-teal">CatBoost · h3_prod_v1.0.0</span>
                </div>

                <div style={{ padding: "14px 16px", borderRadius: 12, background: "var(--apple-surface-subtle)", border: "1px solid var(--hairline)" }}>
                  <CapacityRing selected={50} capacity={50} label="Monday Call Capacity" />
                </div>

                <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
                  <div style={{ fontSize: 12, fontWeight: 600, color: "var(--ink-muted)" }}>Sample Prioritized Cases (Synthetic)</div>
                  {[
                    { id: "IPD-6DJK3MO2", dx: "Heart failure (I50.0) · LAMA discharge", role: "Nurse-1", risk: "56.3%" },
                    { id: "IPD-CQI01G92", dx: "CKD Stage 5 (N18.5) · 9 medications", role: "Pharmacist-1", risk: "28.2%" },
                  ].map((c) => (
                    <div
                      key={c.id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        padding: "10px 12px",
                        borderRadius: 10,
                        border: "1px solid var(--hairline)",
                        background: "#ffffff",
                        gap: 10,
                      }}
                    >
                      <div>
                        <div className="mono" style={{ fontSize: 12.5, fontWeight: 700, color: "var(--accent)" }}>{c.id}</div>
                        <div style={{ fontSize: 12, color: "var(--ink-secondary)" }}>{c.dx}</div>
                      </div>
                      <div style={{ textAlign: "right" }}>
                        <span className="badge badge-danger mono">{c.risk}</span>
                        <div style={{ fontSize: 11, color: "var(--ink-muted)", marginTop: 2 }}>{c.role}</div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          </BlurReveal>
        </div>

        {/* Bottom 3-Pillar Workflow Strip */}
        <section className="process-frame" style={{ marginTop: 36 }}>
          <div className="process-grid">
            <div className="panel">
              <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700, fontSize: 13.5, color: "var(--accent)" }}>
                <Activity size={16} /> 01 · Calibrated Risk Prediction
              </div>
              <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--ink-secondary)" }}>
                Benchmarked 7 model families across 95 discharge-time features with zero future leakage and index-prior probability calibration.
              </p>
            </div>
            <div className="panel">
              <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700, fontSize: 13.5, color: "var(--accent)" }}>
                <Sparkles size={16} /> 02 · Four-Question Explanations
              </div>
              <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--ink-secondary)" }}>
                Translates patient history, TreeSHAP associations, missing labs, and clinical safety checks into clear language for staff.
              </p>
            </div>
            <div className="panel">
              <div style={{ display: "flex", alignItems: "center", gap: 8, fontWeight: 700, fontSize: 13.5, color: "var(--accent)" }}>
                <Users size={16} /> 03 · Protected Team Workflow
              </div>
              <p style={{ margin: "8px 0 0", fontSize: 13, color: "var(--ink-secondary)" }}>
                Deduplicates repeated patient stays, assigns work across 2 nurses and 1 pharmacist, and exports a 1-page Monday call list PDF.
              </p>
            </div>
          </div>
        </section>
      </main>
    </div>
  );
};
