import React, { useState } from "react";
import { ArrowRight, Check } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";
import { BrandLogo } from "../components/VisualWidgets";
import heroImg from "../assets/hospital_hero.jpg";

const DEMO_ROLES = [
  { username: "coordinator", title: "Maya", role: "Care coordinator", desc: "Builds Monday call lists, resolves duplicates, and balances nurse/pharmacist assignments." },
  { username: "nurse1", title: "Nurse Priya", role: "Ward nurse", desc: "Reviews discharge summaries, conducts outreach calls, and schedules outpatient follow-ups." },
  { username: "pharmacist1", title: "Dr. Arjun", role: "Hospital pharmacist", desc: "Performs medication reconciliation for polypharmacy discharges and high-risk regimens." },
  { username: "reviewer", title: "Dr. Rao", role: "Clinical reviewer", desc: "Reviews safety escalations, signs off on weekly call lists, and inspects audit records." },
  { username: "admin", title: "Hospital admin", role: "Operations administrator", desc: "Adjusts weekly outreach capacity, team availability, and configuration snapshots." },
];

export const LoginPage: React.FC = () => {
  const { login } = useAuth();
  const [username, setUsername] = useState("coordinator");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleEnter = async (selectedUser = username) => {
    setError(null);
    setLoading(true);
    try {
      await login(selectedUser, "");
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to connect to local hospital backend.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", background: "var(--paper-bg)", color: "var(--ink-primary)" }}>
      {/* Quiet Top Navigation */}
      <header
        style={{
          borderBottom: "1px solid var(--hairline)",
          background: "rgba(247, 246, 242, 0.92)",
          backdropFilter: "blur(8px)",
          position: "sticky",
          top: 0,
          zIndex: 20,
        }}
      >
        <div
          style={{
            maxWidth: 1200,
            margin: "0 auto",
            padding: "14px 28px",
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            gap: 16,
            flexWrap: "wrap",
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <BrandLogo />
            <div>
              <div style={{ fontWeight: 600, fontSize: 14.5, letterSpacing: "-0.01em" }}>Chandrapuri District Hospital</div>
              <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>Readmission triage workbench</div>
            </div>
          </div>

          <nav style={{ display: "flex", alignItems: "center", gap: 24, flexWrap: "wrap" }} aria-label="Landing sections">
            <a href="#preview" style={{ fontSize: 13.5, color: "var(--ink-secondary)", textDecoration: "none", fontWeight: 500 }}>Call sheet</a>
            <a href="#workflow" style={{ fontSize: 13.5, color: "var(--ink-secondary)", textDecoration: "none", fontWeight: 500 }}>Clinical safety</a>
            <a href="#roles" style={{ fontSize: 13.5, color: "var(--ink-secondary)", textDecoration: "none", fontWeight: 500 }}>Staff roles</a>
            <button type="button" className="btn btn-primary" onClick={() => handleEnter(username)} disabled={loading}>
              {loading ? "Opening..." : "Open workbench"} <ArrowRight size={14} />
            </button>
          </nav>
        </div>
      </header>

      {/* Editorial Scene Hero */}
      <section
        style={{
          position: "relative",
          minHeight: 560,
          display: "flex",
          alignItems: "center",
          borderBottom: "1px solid var(--hairline)",
          overflow: "hidden",
          background: "#ebe7df",
        }}
      >
        <img
          src={heroImg}
          alt="Sunlit hospital care station at Chandrapuri District Hospital"
          style={{
            position: "absolute",
            inset: 0,
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition: "center right",
          }}
        />
        {/* Calm left-side reading veil so headline sits cleanly on the plaster negative space */}
        <div
          aria-hidden="true"
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(90deg, rgba(247, 246, 242, 0.96) 0%, rgba(247, 246, 242, 0.88) 42%, rgba(247, 246, 242, 0.12) 72%, rgba(247, 246, 242, 0.0) 100%)",
          }}
        />

        <div style={{ position: "relative", zIndex: 1, maxWidth: 1200, width: "100%", margin: "0 auto", padding: "56px 28px" }}>
          <div style={{ maxWidth: 520 }}>
            <div style={{ fontSize: 13, fontWeight: 500, color: "var(--accent)", marginBottom: 12 }}>
              Chandrapuri District Hospital · Offline synthetic prototype
            </div>
            <h1
              style={{
                margin: "0 0 16px",
                fontSize: "clamp(32px, 4.2vw, 44px)",
                fontWeight: 600,
                lineHeight: 1.12,
                letterSpacing: "-0.025em",
                color: "var(--ink-primary)",
              }}
            >
              Fifty outreach calls a week. Know who needs them most.
            </h1>
            <p style={{ margin: "0 0 24px", fontSize: 15.5, color: "var(--ink-secondary)", lineHeight: 1.6 }}>
              Every week, over two hundred patients leave the wards while two nurses and one pharmacist can only follow up with fifty. This workbench turns discharge records into one clinician-reviewed Monday call list.
            </p>

            {error && (
              <div className="banner banner-danger" role="alert" style={{ marginBottom: 16 }}>
                {error}
              </div>
            )}

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleEnter(username);
              }}
              style={{ display: "flex", gap: 10, flexWrap: "wrap", alignItems: "flex-end" }}
            >
              <div style={{ flex: "1 1 240px" }}>
                <label htmlFor="login-user" style={{ display: "block", fontSize: 12.5, fontWeight: 500, color: "var(--ink-secondary)", marginBottom: 6 }}>
                  Enter workbench as role
                </label>
                <select
                  id="login-user"
                  className="select"
                  style={{ width: "100%", height: 40 }}
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                >
                  {DEMO_ROLES.map((r) => (
                    <option key={r.username} value={r.username}>
                      {r.title} — {r.role}
                    </option>
                  ))}
                </select>
              </div>
              <button type="submit" className="btn btn-primary" disabled={loading} style={{ height: 40, padding: "0 20px" }}>
                {loading ? "Opening..." : "Open care workbench"} <ArrowRight size={15} />
              </button>
            </form>
          </div>
        </div>
      </section>

      {/* Full-Width Live Product Frame Preview */}
      <section id="preview" style={{ maxWidth: 1200, margin: "0 auto", padding: "52px 28px 36px" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-end", gap: 16, flexWrap: "wrap", marginBottom: 18 }}>
          <div>
            <h2 style={{ margin: 0, fontSize: 22, fontWeight: 600, letterSpacing: "-0.015em" }}>
              Monday morning call sheet, ready for rounds
            </h2>
            <p style={{ margin: "6px 0 0", fontSize: 14, color: "var(--ink-secondary)", maxWidth: 620 }}>
              Duplicate registrations are consolidated into a single outreach slot, clinical safety flags stay visible regardless of rank, and each patient links to a plain-language care summary.
            </p>
          </div>
          <div className="mono" style={{ fontSize: 12.5, color: "var(--ink-muted)" }}>
            Model h3_prod_v1.0.0 · Calibrated probabilities
          </div>
        </div>

        <div className="process-frame">
          <div className="table-wrap" style={{ borderRadius: 8 }}>
            <table className="clinical">
              <thead>
                <tr>
                  <th>Priority</th>
                  <th>Patient encounter</th>
                  <th>Primary clinical driver</th>
                  <th>30-day risk</th>
                  <th>Assigned staff</th>
                  <th>Recommended action</th>
                </tr>
              </thead>
              <tbody>
                {[
                  { rank: "#1", enc: "IPD-6DJK3MO2", dx: "Heart failure (I50.0) · Left against medical advice · 6 prior stays", risk: "56.3%", staff: "Nurse-1", action: "Clinician escalation" },
                  { rank: "#2", enc: "IPD-4PGAMFOI", dx: "Chronic kidney disease (N18.5) · Emergency admission", risk: "40.7%", staff: "Nurse-2", action: "Clinician escalation" },
                  { rank: "#5", enc: "IPD-CQI01G92", dx: "Chronic kidney disease (N18.5) · 9 discharge medications", risk: "28.2%", staff: "Pharmacist-1", action: "Medication reconciliation" },
                  { rank: "#9", enc: "IPD-LIG4VLSX", dx: "Pneumonia (J18.9) · No follow-up appointment scheduled", risk: "23.7%", staff: "Nurse-2", action: "Follow-up coordination" },
                ].map((row) => (
                  <tr key={row.enc}>
                    <td className="mono" style={{ fontWeight: 600 }}>{row.rank}</td>
                    <td className="mono" style={{ color: "var(--accent)", fontWeight: 600 }}>{row.enc}</td>
                    <td style={{ color: "var(--ink-secondary)" }}>{row.dx}</td>
                    <td className="mono" style={{ fontWeight: 600, color: "var(--danger)" }}>{row.risk}</td>
                    <td style={{ color: "var(--ink-secondary)" }}>{row.staff}</td>
                    <td style={{ fontWeight: 500 }}>{row.action}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Operational Boundaries & Clinical Workflow */}
      <section id="workflow" style={{ maxWidth: 1200, margin: "0 auto", padding: "32px 28px 40px" }}>
        <div className="grid-2" style={{ gap: 28, alignItems: "start" }}>
          <div>
            <h2 style={{ margin: "0 0 10px", fontSize: 22, fontWeight: 600, letterSpacing: "-0.015em" }}>
              Designed around hospital constraints and clinical authority
            </h2>
            <p style={{ margin: "0 0 18px", fontSize: 14, color: "var(--ink-secondary)", lineHeight: 1.6 }}>
              Prediction scores alone do not run a ward. The workbench enforces strict clinical boundaries so model outputs assist nurses, pharmacists, and doctors without making autonomous medical decisions.
            </p>
            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {[
                "Every recommendation is reviewed and approved by hospital staff",
                "Pharmacist medication reviews defer safely rather than shifting to nurses when unavailable",
                "Missing lab values are flagged as uncertain data rather than clinical abnormalities",
                "Readmission probability never replaces emergency triage or urgent assessment",
              ].map((line) => (
                <div key={line} style={{ display: "flex", alignItems: "flex-start", gap: 10, fontSize: 13.5, color: "var(--ink-primary)" }}>
                  <Check size={16} style={{ color: "var(--accent)", marginTop: 2, flexShrink: 0 }} />
                  <span>{line}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="panel" style={{ padding: "8px 20px" }}>
            {[
              { label: "Labeled training cohort", value: "20,044 stays", sub: "Strict discharge-time features with zero future leakage" },
              { label: "Test cohort evaluated", value: "5,486 stays", sub: "26 Monday-to-Sunday discharge weeks" },
              { label: "Weekly outreach limit", value: "50 unique patients", sub: "2 ward nurses + 1 pharmacist, configurable for surge scenarios" },
              { label: "External API dependency", value: "None (100% offline)", sub: "Frozen CatBoost engine, TreeSHAP, and SQLite run locally" },
            ].map((row, idx, arr) => (
              <div
                key={row.label}
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "baseline",
                  gap: 16,
                  padding: "14px 0",
                  borderBottom: idx < arr.length - 1 ? "1px solid var(--hairline)" : "none",
                }}
              >
                <div>
                  <div style={{ fontWeight: 500, fontSize: 13.5 }}>{row.label}</div>
                  <div style={{ fontSize: 12.5, color: "var(--ink-muted)" }}>{row.sub}</div>
                </div>
                <div className="mono" style={{ fontWeight: 600, fontSize: 14, whiteSpace: "nowrap" }}>{row.value}</div>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Direct Role Launchpad */}
      <section id="roles" style={{ maxWidth: 1200, margin: "0 auto", padding: "16px 28px 64px" }}>
        <h2 style={{ margin: "0 0 14px", fontSize: 20, fontWeight: 600, letterSpacing: "-0.015em" }}>
          Enter by hospital role
        </h2>
        <div className="panel" style={{ padding: "4px 20px" }}>
          {DEMO_ROLES.map((r, idx) => (
            <div
              key={r.username}
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: 16,
                flexWrap: "wrap",
                padding: "14px 0",
                borderBottom: idx < DEMO_ROLES.length - 1 ? "1px solid var(--hairline)" : "none",
              }}
            >
              <div>
                <div style={{ fontWeight: 600, fontSize: 14 }}>
                  {r.title} <span style={{ fontWeight: 400, color: "var(--ink-muted)" }}>· {r.role}</span>
                </div>
                <div style={{ fontSize: 13, color: "var(--ink-secondary)", marginTop: 2 }}>{r.desc}</div>
              </div>
              <button
                type="button"
                className="btn btn-sm"
                onClick={() => handleEnter(r.username)}
                disabled={loading}
              >
                Enter as {r.title} <ArrowRight size={13} />
              </button>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
};
