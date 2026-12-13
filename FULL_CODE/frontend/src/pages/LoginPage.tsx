import React, { useState } from "react";
import { useAuth } from "../context/AuthContext";
import { ApiError } from "../api/client";

const DEMO_ROLES = [
  { username: "coordinator", label: "Maya — Care Coordinator", desc: "Generate worklists, assign staff, run impact" },
  { username: "reviewer", label: "Dr. Rao — Clinical Reviewer", desc: "Approve worklists & interventions, audit access" },
  { username: "nurse1", label: "Nurse Priya — Nurse-1", desc: "Record outreach attempts & complete nurse tasks" },
  { username: "pharmacist1", label: "Dr. Arjun — Pharmacist-1", desc: "Approve & complete medication reconciliation" },
  { username: "admin", label: "System Admin", desc: "Full access including config & demo reset" },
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
      await login(username.trim(), password);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to sign in.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", background: "var(--navy-900)", padding: 16 }}>
      <div className="panel" style={{ width: "100%", maxWidth: 440, padding: 24 }}>
        <div style={{ borderBottom: "1px solid var(--border)", paddingBottom: 12, marginBottom: 16 }}>
          <div style={{ fontSize: 12, fontWeight: 700, color: "var(--teal-700)", textTransform: "uppercase", letterSpacing: "0.04em" }}>
            Chandrapuri District Hospital · HC-03
          </div>
          <h1 style={{ margin: "4px 0 0", fontSize: 20 }}>Care Coordination Sign In</h1>
          <p style={{ margin: "4px 0 0", fontSize: 12.5, color: "var(--text-secondary)" }}>
            Offline clinical decision-support prototype operating exclusively on official synthetic data.
          </p>
        </div>

        <div className="banner banner-info">
          <span>
            Prototype local authentication only (not a certified hospital SSO). Select a demo username below and enter its configured local passphrase from your team documentation.
          </span>
        </div>

        {error && (
          <div className="banner banner-danger" role="alert">
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
          <div>
            <label htmlFor="login-role" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 4 }}>
              Demo Role / Username
            </label>
            <select
              id="login-role"
              className="select"
              style={{ width: "100%" }}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            >
              {DEMO_ROLES.map((r) => (
                <option key={r.username} value={r.username}>
                  {r.label} ({r.username})
                </option>
              ))}
            </select>
            <div style={{ fontSize: 11.5, color: "var(--text-muted)", marginTop: 3 }}>
              {DEMO_ROLES.find((r) => r.username === username)?.desc}
            </div>
          </div>

          <div>
            <label htmlFor="login-password" style={{ display: "block", fontSize: 12, fontWeight: 600, marginBottom: 4 }}>
              Password
            </label>
            <input
              id="login-password"
              type="password"
              className="input"
              style={{ width: "100%" }}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter demo password"
              required
            />
          </div>

          <button type="submit" className="btn btn-primary" disabled={loading} style={{ justifyContent: "center", padding: "9px 14px" }}>
            {loading ? "Signing in..." : "Sign In to Workbench"}
          </button>
        </form>
      </div>
    </div>
  );
};
