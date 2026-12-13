import React, { useState } from "react";
import { ShieldAlert, HeartPulse } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";
import { SpotlightCard, BlurReveal } from "../components/reactbits/MotionPrimitives";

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
        display: "grid",
        placeItems: "center",
        padding: 24,
        background:
          "radial-gradient(circle at 22% 18%, rgba(11, 110, 114, 0.07), transparent 46%), radial-gradient(circle at 80% 82%, rgba(212, 205, 194, 0.35), transparent 52%), #f5f3ee",
      }}
    >
      <BlurReveal>
        <SpotlightCard
          className="panel"
          style={{
            width: "min(450px, 100%)",
            padding: "34px 34px",
            borderRadius: 20,
          }}
        >
          <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 12 }}>
            <div style={{ width: 42, height: 42, borderRadius: 12, background: "var(--accent-soft)", color: "var(--accent)", display: "grid", placeItems: "center" }}>
              <HeartPulse size={22} />
            </div>
            <div>
              <div style={{ fontSize: 11.5, fontWeight: 600, color: "var(--accent)", letterSpacing: "0.03em" }}>
                CHANDRAPURI DISTRICT HOSPITAL · HC-03
              </div>
              <h1 style={{ margin: 0, fontSize: 22, fontWeight: 700, letterSpacing: "-0.02em" }}>Care Coordination</h1>
            </div>
          </div>

          <p style={{ margin: "0 0 18px", fontSize: 13.5, color: "var(--ink-secondary)" }}>
            Prioritize up to 50 discharged patients each week for timely nurse and pharmacist follow-up.
          </p>

          <div className="banner banner-info" style={{ fontSize: 12.5 }}>
            <ShieldAlert size={16} style={{ flexShrink: 0, marginTop: 1 }} />
            <div>
              <strong>Offline Prototype:</strong> Uses official synthetic hospital records only. Choose a team role below to continue.
            </div>
          </div>

          {error && (
            <div className="banner banner-danger" role="alert">
              {error}
            </div>
          )}

          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 16 }}>
            <div>
              <label htmlFor="login-user" style={{ display: "block", fontSize: 12.5, fontWeight: 600, marginBottom: 6 }}>
                Team Role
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

            <button type="submit" className="btn btn-primary" disabled={loading} style={{ justifyContent: "center", padding: "11px 16px", fontSize: 14 }}>
              {loading ? "Opening..." : "Open Care Workbench"}
            </button>
          </form>
        </SpotlightCard>
      </BlurReveal>
    </div>
  );
};
