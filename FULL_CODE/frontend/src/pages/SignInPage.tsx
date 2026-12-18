import React, { useState } from "react";
import { useNavigate } from "react-router-dom";
import { AlertTriangle, ArrowLeft, ArrowRight, KeyRound, ShieldCheck, Stethoscope, UserCheck } from "lucide-react";
import { ApiError } from "../api/client";
import { roleHomePath, useAuth } from "../context/AuthContext";
import { BrandLogo } from "../components/VisualWidgets";

const STAFF_ROLES = [
  {
    username: "registrar1",
    title: "Patient Registration Officer",
    subtitle: "Meera · Patient intake, PDF extraction, CSV onboarding & enrollment codes only",
    targetLabel: "Registration Desk",
  },
  {
    username: "coordinator",
    title: "Care Coordinator",
    subtitle: "Maya · Overview, P1/P2/P3 call list generation, staff workload & analytics",
    targetLabel: "Operations Hub",
  },
  {
    username: "nurse1",
    title: "Ward Nurse / Outreach",
    subtitle: "Nurse Priya · Follow-up call queue, worsening recovery tracker & +1 updates",
    targetLabel: "Nurse Call Queue",
  },
  {
    username: "pharmacist1",
    title: "Hospital Pharmacist",
    subtitle: "Dr. Arjun · Medication review care journey, proposals & patient profiles",
    targetLabel: "Medication Queue",
  },
  {
    username: "reviewer",
    title: "Clinical Reviewer",
    subtitle: "Dr. Rao · Approve worklists/agent proposals, fairness & audit verification",
    targetLabel: "Reviewer Approvals",
  },
  {
    username: "admin",
    title: "Hospital Administrator",
    subtitle: "System Admin · Capacity config, +1 shadow retraining, audit & governance",
    targetLabel: "Admin & Shadow ML",
  },
];

export const SignInPage: React.FC = () => {
  const { login, enterOfflineRole } = useAuth();
  const navigate = useNavigate();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [backendDown, setBackendDown] = useState(false);
  const passwordInputRef = React.useRef<HTMLInputElement | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBackendDown(false);
    setLoading(true);
    try {
      const authed = await login(username.trim(), password);
      navigate(roleHomePath(authed.role));
    } catch (err) {
      const msg = err instanceof ApiError ? err.detail : "Sign-in failed. Check credentials or backend status.";
      setError(msg);
      if (err instanceof ApiError && (err.status === 0 || err.status >= 500)) {
        setBackendDown(true);
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSelectRole = (roleUsername: string) => {
    setError(null);
    setBackendDown(false);
    setUsername(roleUsername);
    setPassword("");
    window.setTimeout(() => passwordInputRef.current?.focus(), 0);
  };

  return (
    <div
      className="bg-dot-grain"
      style={{
        minHeight: "100vh",
        padding: "32px 24px",
        display: "flex",
        flexDirection: "column",
        justifyContent: "center",
        backgroundColor: "#F2EFE2",
        color: "var(--soot)",
      }}
    >
      <div style={{ maxWidth: 980, width: "100%", margin: "0 auto" }}>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 24 }}>
          <button type="button" className="btn btn-sm" onClick={() => navigate("/landing")}>
            <ArrowLeft size={14} /> Back to Overview
          </button>
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <BrandLogo size={24} />
            <span className="mono" style={{ fontWeight: 700, fontSize: 13, letterSpacing: "0.14em" }}>LUMERA</span>
          </div>
        </div>

        <div className="grid-2" style={{ gap: 24, alignItems: "stretch" }}>
          {/* Left: Unified Credentials Sign-In */}
          <div className="glass-panel" style={{ padding: 28, display: "flex", flexDirection: "column", justifyContent: "space-between" }}>
            <div>
              <div className="mono" style={{ fontSize: 10.5, fontWeight: 600, color: "var(--moss)", letterSpacing: "0.1em", marginBottom: 8 }}>
                UNIFIED HOSPITAL SIGN-IN
              </div>
              <h1 className="font-display" style={{ margin: "0 0 8px", fontSize: 34, fontWeight: 400, lineHeight: 1.08 }}>
                Sign in to your clinical workspace.
              </h1>
              <p style={{ margin: "0 0 22px", fontSize: 13.5, color: "var(--ink-secondary)", lineHeight: 1.55 }}>
                Your backend-verified role determines authorized views, actions, and approval gates.
              </p>

              <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <span style={{ fontSize: 12.5, fontWeight: 600 }}>Staff Username</span>
                  <input
                    className="input"
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    placeholder="e.g. registrar1, coordinator, nurse1, pharmacist1, reviewer, admin"
                    required
                    autoComplete="username"
                  />
                </label>

                <label style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  <span style={{ fontSize: 12.5, fontWeight: 600 }}>Password</span>
                  <input
                    ref={passwordInputRef}
                    className="input"
                    type="password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder={username ? `Enter assigned password for ${username}` : "Enter staff password"}
                    required
                    autoComplete="current-password"
                  />
                </label>

                <button type="submit" className="btn btn-primary" disabled={loading} style={{ marginTop: 6, justifyContent: "center" }}>
                  <KeyRound size={14} />
                  <span>{loading ? "Authenticating..." : "Sign In"}</span>
                </button>
              </form>

              {error && (
                <div className="banner banner-danger" role="alert" style={{ marginTop: 16 }}>
                  <AlertTriangle size={15} style={{ flexShrink: 0 }} />
                  <div style={{ flex: 1 }}>
                    <div>{error}</div>
                    {backendDown && (
                      <button
                        type="button"
                        className="btn btn-sm"
                        style={{ marginTop: 8 }}
                        onClick={() => {
                          enterOfflineRole("coordinator");
                          navigate("/dashboard");
                        }}
                      >
                        Open Read-Only Offline Preview <ArrowRight size={13} />
                      </button>
                    )}
                  </div>
                </div>
              )}
            </div>

            <div className="glass-subtle" style={{ marginTop: 20, padding: "10px 14px", fontSize: 11.5, color: "var(--ink-muted)", display: "flex", gap: 8, alignItems: "center" }}>
              <ShieldCheck size={15} style={{ color: "var(--moss)", flexShrink: 0 }} />
              <span>Authorization is enforced server-side via HMAC-SHA256 tokens and backend role permissions.</span>
            </div>
          </div>

          {/* Right: Prototype Demo Role Selector */}
          <div className="glass-panel" style={{ padding: 28 }}>
            <div className="mono" style={{ fontSize: 10.5, fontWeight: 600, color: "var(--ink-muted)", letterSpacing: "0.1em", marginBottom: 8 }}>
              ROLE CREDENTIAL DIRECTORY (SELECT TO FILL USERNAME)
            </div>
            <h2 style={{ margin: "0 0 6px", fontSize: 18, fontWeight: 600 }}>Role-Specific Workspaces</h2>
            <p style={{ margin: "0 0 16px", fontSize: 12.5, color: "var(--ink-secondary)" }}>
              Each hospital account has its own password (<code>H3_STAFF_PASSWORD_&lt;ROLE&gt;</code>) and opens only the screens authorized for that clinical role.
            </p>

            <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
              {STAFF_ROLES.map((r) => (
                <button
                  key={r.username}
                  type="button"
                  disabled={loading}
                  onClick={() => handleSelectRole(r.username)}
                  className="glass-subtle"
                  style={{
                    padding: "12px 14px",
                    textAlign: "left",
                    cursor: "pointer",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    gap: 12,
                    border: username === r.username ? "1.5px solid var(--moss)" : "1px solid var(--hairline)",
                    transition: "transform 0.15s ease, border-color 0.15s ease",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "flex-start", gap: 10 }}>
                    {r.username === "reviewer" ? (
                      <UserCheck size={16} style={{ color: "var(--moss)", marginTop: 2, flexShrink: 0 }} />
                    ) : (
                      <Stethoscope size={16} style={{ color: "var(--moss)", marginTop: 2, flexShrink: 0 }} />
                    )}
                    <div>
                      <div style={{ fontSize: 13.5, fontWeight: 600, color: "var(--soot)" }}>{r.title}</div>
                      <div style={{ fontSize: 11.5, color: "var(--ink-muted)", marginTop: 2 }}>{r.subtitle}</div>
                    </div>
                  </div>
                  <span className="badge badge-neutral mono" style={{ fontSize: 10, flexShrink: 0 }}>
                    {r.targetLabel} <ArrowRight size={11} />
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
