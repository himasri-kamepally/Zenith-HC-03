import React, { useEffect, useState } from "react";
import { BrowserRouter, Link, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, ArrowRight } from "lucide-react";
import { apiRequest, ApiError } from "./api/client";
import type { WeekSummary } from "./api/types";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { AppShell } from "./components/AppShell";
import { BrandLogo } from "./components/VisualWidgets";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { PatientsPage } from "./pages/PatientsPage";
import { CallListPage } from "./pages/CallListPage";
import { WorkflowPage } from "./pages/WorkflowPage";
import { StaffPage } from "./pages/StaffPage";
import { InsightsPage } from "./pages/InsightsPage";
import { FairnessPage } from "./pages/FairnessPage";
import { ModelLabPage } from "./pages/ModelLabPage";
import { ConnectedCarePage } from "./pages/ConnectedCarePage";
import { AuditPage, ConfigPage } from "./pages/ConfigAndAuditPages";
import { SignInPage } from "./pages/SignInPage";
import { RegistrationPage } from "./pages/RegistrationPage";
import { RecoveryMonitoringPage } from "./pages/RecoveryMonitoringPage";
import { AgentActivityPage } from "./pages/AgentActivityPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 15_000 },
  },
});

const GATE_ROLES = [
  { username: "coordinator", label: "Maya — Care Coordinator" },
  { username: "nurse1", label: "Nurse Priya — Ward Nurse" },
  { username: "pharmacist1", label: "Dr. Arjun — Hospital Pharmacist" },
  { username: "reviewer", label: "Dr. Rao — Clinical Reviewer" },
  { username: "admin", label: "Hospital Admin — Operations" },
];

const DirectDashboardGate: React.FC = () => {
  const { demoLogin, enterOfflineRole } = useAuth();
  const [role, setRole] = useState("coordinator");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [backendDown, setBackendDown] = useState(false);

  const handleSignIn = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBackendDown(false);
    setLoading(true);
    try {
      await demoLogin(role);
    } catch (err) {
      setError(err instanceof ApiError ? err.detail : "Unable to reach local FastAPI backend.");
      if (err instanceof ApiError && (err.status === 0 || err.status >= 500)) {
        setBackendDown(true);
      }
    } finally {
      setLoading(false);
    }
  };

  return (
    <div
      style={{
        minHeight: "100vh",
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        padding: 24,
        background: "linear-gradient(145deg, #F2EFE2 0%, rgba(179, 201, 214, 0.45) 55%, rgba(152, 170, 157, 0.35) 100%)",
      }}
    >
      <div className="panel" style={{ width: "100%", maxWidth: 480, padding: 28 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 18 }}>
          <BrandLogo />
          <div>
            <div style={{ fontWeight: 600, fontSize: 15 }}>Lumera · Clinical Intelligence</div>
            <div style={{ fontSize: 12, color: "var(--ink-muted)" }}>Select a clinical role to open this workspace route</div>
          </div>
        </div>

        {error && (
          <div className="banner banner-danger" role="alert" style={{ flexDirection: "column", gap: 10 }}>
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <AlertTriangle size={16} style={{ flexShrink: 0 }} />
              <span>{error}</span>
            </div>
            {backendDown && (
              <button type="button" className="btn btn-sm" onClick={() => enterOfflineRole(role)}>
                Open Read-Only Offline Preview <ArrowRight size={13} />
              </button>
            )}
          </div>
        )}

        <form onSubmit={handleSignIn} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
          <div>
            <label htmlFor="gate-role" style={{ display: "block", fontSize: 12, fontWeight: 600, color: "var(--ink-secondary)", marginBottom: 6 }}>
              Workspace Role
            </label>
            <select id="gate-role" className="select" style={{ width: "100%", height: 40 }} value={role} onChange={(e) => setRole(e.target.value)}>
              {GATE_ROLES.map((r) => (
                <option key={r.username} value={r.username}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>
          <div style={{ display: "flex", gap: 10, justifyContent: "space-between", alignItems: "center", flexWrap: "wrap" }}>
            <Link to="/landing" className="btn btn-sm">
              <ArrowLeft size={13} /> Back to Landing
            </Link>
            <button type="submit" className="btn btn-primary" disabled={loading}>
              {loading ? "Authenticating..." : "Enter Workspace"} <ArrowRight size={14} />
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};

const AuthenticatedApp: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const [selectedWeek, setSelectedWeek] = useState("2025-11-24");

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
    enabled: Boolean(user && !user.offlineMode),
  });

  useEffect(() => {
    const wks = weeksQ.data?.weeks;
    if (wks && wks.length > 0 && !wks.some((w) => w.week === selectedWeek)) {
      setSelectedWeek(wks[wks.length - 1].week);
    }
  }, [weeksQ.data, selectedWeek]);

  const wrap = (title: string, description: string, node: React.ReactNode) => {
    if (!user) return <DirectDashboardGate />;
    return (
      <AppShell title={title} description={description} selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
        {node}
      </AppShell>
    );
  };

  return (
    <Routes>
      {/* Landing & Unified Staff Sign-In */}
      <Route path="/landing" element={<LoginPage />} />
      <Route path="/signin" element={<SignInPage />} />
      <Route path="/login" element={<Navigate to="/signin" replace />} />
      <Route
        path="/"
        element={
          user ? (
            <AppShell
              title="Overview"
              description="Discharge encounters, risk summary, and weekly 50-patient outreach capacity"
              selectedWeek={selectedWeek}
              onWeekChange={setSelectedWeek}
            >
              <OverviewPage selectedWeek={selectedWeek} />
            </AppShell>
          ) : (
            <LoginPage />
          )
        }
      />

      {/* 7 Primary Lumera Navigation Sections */}
      <Route
        path="/dashboard"
        element={wrap(
          "Overview",
          "Discharge encounters, risk summary, and weekly 50-patient outreach capacity",
          <OverviewPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/registration"
        element={wrap(
          "Patient Registration & Intake",
          "Upload discharge PDFs, review extracted clinical fields, import CSVs, and issue Android enrollment codes",
          <RegistrationPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/recovery"
        element={wrap(
          "Recovery Monitoring",
          "Post-discharge wearable telemetry, Fire-Boltt FB BSW052 device state, and recovery queue",
          <RecoveryMonitoringPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/agent-activity"
        element={wrap(
          "Clinical Proposals & Review",
          "Agentic care-coordination proposals, staff workload, and human clinician approval gates",
          <AgentActivityPage />
        )}
      />
      <Route
        path="/patients"
        element={wrap(
          "Patients",
          "Searchable synthetic discharge encounters, calibrated risk scores, and CSV batch scoring",
          <PatientsPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/call-list"
        element={wrap(
          "Priority Call List",
          "Resource-constrained 50-patient weekly outreach worklist (Operational vs Official modes)",
          <CallListPage selectedWeek={selectedWeek} initialTab="selected" />
        )}
      />
      <Route
        path="/risk-analytics"
        element={wrap(
          "Risk Analytics",
          "Scenario-based readmissions averted estimation and operational risk band exploration",
          <InsightsPage selectedWeek={selectedWeek} initialTab="impact" />
        )}
      />
      <Route
        path="/fairness"
        element={wrap(
          "Fairness & Validation",
          "Subgroup calibration, ranking, and allocation audit across age, sex, and payer type",
          <FairnessPage />
        )}
      />
      <Route
        path="/model-info"
        element={wrap(
          "Model Information",
          "Frozen CatBoost verification, 7-model benchmarks, checksums, and live synthetic playground",
          <ModelLabPage />
        )}
      />
      <Route
        path="/connected-care"
        element={wrap(
          "Connected Care",
          "Planned future Android and wearable longitudinal monitoring integration (not yet active)",
          <ConnectedCarePage />
        )}
      />

      {/* Secondary Operations & Governance Routes */}
      <Route
        path="/care-journey"
        element={wrap(
          "Care Journey",
          "Guide each patient through review, staff assignment, outreach, and completion",
          <WorkflowPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/team-workload"
        element={wrap(
          "Team Workload",
          "Balance outreach across two nurses and one pharmacist while respecting role boundaries",
          <StaffPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/config"
        element={wrap(
          "Configuration",
          "Adjust weekly outreach capacity, reserve waitlist size, and team availability",
          <ConfigPage />
        )}
      />
      <Route
        path="/audit"
        element={
          !user ? (
            <DirectDashboardGate />
          ) : hasPermission("audit:read") ? (
            <AppShell
              title="Audit History"
              description="Tamper-evident log of clinical reviews, assignments, and configuration updates"
              selectedWeek={selectedWeek}
              onWeekChange={setSelectedWeek}
            >
              <AuditPage />
            </AppShell>
          ) : (
            <Navigate to="/dashboard" replace />
          )
        }
      />

      {/* Backward-compatible aliases */}
      <Route path="/priority-patients" element={<Navigate to="/call-list" replace />} />
      <Route path="/insights" element={<Navigate to="/risk-analytics" replace />} />
      <Route path="/impact" element={<Navigate to="/risk-analytics" replace />} />
      <Route path="/model-intelligence" element={<Navigate to="/model-info" replace />} />
      <Route path="/model-lab" element={<Navigate to="/model-info" replace />} />
      <Route path="/workflow" element={<Navigate to="/care-journey" replace />} />
      <Route path="/staff" element={<Navigate to="/team-workload" replace />} />
      <Route path="*" element={<Navigate to={user ? "/dashboard" : "/"} replace />} />
    </Routes>
  );
};

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <ToastProvider>
          <BrowserRouter>
            <AuthenticatedApp />
          </BrowserRouter>
        </ToastProvider>
      </AuthProvider>
    </QueryClientProvider>
  );
}

export default App;
