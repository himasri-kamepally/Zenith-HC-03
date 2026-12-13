import React, { useState } from "react";
import { ShieldAlert, HeartPulse } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";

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
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      await login(username, password);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Sign-in failed. Verify the backend is running.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "grid", placeItems: "center", background: "var(--navy-950)", padding: 20 }}>
      <div
        className="panel"
        style={{
          width: "min(460px, 100%)",
          padding: "28px 30px",
          borderTop: "4px solid var(--teal-600)",
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 8 }}>
          <div style={{ width: 34, height: 34, borderRadius: 8, background: "var(--teal-50)", color: "var(--teal-700)", display: "grid", placeItems: "center" }}>
            <HeartPulse size={18} />
          </div>
          <div>
            <div style={{ fontSize: 11, fontWeight: 700, color: "var(--teal-700)", letterSpacing: "0.05em" }}>
              CHANDRAPURI DISTRICT HOSPITAL · HC-03
            </div>
            <h1 style={{ margin: 0, fontSize: 20, fontWeight: 700 }}>Care Coordination Sign In</h1>
          </div>
        </div>

        <p style={{ margin: "6px 0 16px", fontSize: 13, color: "var(--text-secondary)" }}>
          Help our two nurses and one pharmacist prioritize up to 50 discharged patients each week for timely follow-up.
        </p>

        <div className="banner banner-info" style={{ fontSize: 12 }}>
          <ShieldAlert size={16} style={{ flexShrink: 0, marginTop: 1 }} />
          <div>
            <strong>Offline Prototype Notice:</strong> Operates exclusively on official synthetic hospital records. Select your role and enter the local passphrase from your team documentation.
          </div>
        </div>

        {error && (
          <div className="banner banner-danger" role="alert">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div>
            <label htmlFor="login-user" style={{ display: "block", fontSize: 12.5, fontWeight: 600, marginBottom: 5 }}>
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
            <div style={{ fontSize: 12, color: "var(--text-muted)", marginTop: 4 }}>
              {DEMO_ROLES.find((r) => r.username === username)?.desc}
            </div>
          </div>

          <div>
            <label htmlFor="login-password" style={{ display: "block", fontSize: 12.5, fontWeight: 600, marginBottom: 5 }}>
              Passphrase
            </label>
            <input
              id="login-password"
              type="password"
              className="input"
              style={{ width: "100%" }}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter local passphrase"
              required
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={loading} style={{ justifyContent: "center", padding: "10px 14px" }}>
            {loading ? "Signing in..." : "Open Care Workbench"}
          </button>
        </form>
      </div>
    </div>
  );
};
