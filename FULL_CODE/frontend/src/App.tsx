import React, { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { apiRequest } from "./api/client";
import type { WeekSummary } from "./api/types";
import { AuthProvider, isPathAllowedForRole, roleHomePath, useAuth } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { AppShell } from "./components/AppShell";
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

const AuthenticatedApp: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const [selectedWeek, setSelectedWeek] = useState("2025-11-24");
  const didInitLatestWeek = React.useRef(false);

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
    enabled: Boolean(user && !user.offlineMode),
  });

  useEffect(() => {
    const wks = weeksQ.data?.weeks;
    if (wks && wks.length > 0) {
      if (!didInitLatestWeek.current || !wks.some((w) => w.week === selectedWeek)) {
        didInitLatestWeek.current = true;
        setSelectedWeek(wks[wks.length - 1].week);
      }
    }
  }, [weeksQ.data, selectedWeek]);

  const wrap = (routePath: string, title: string, description: string, node: React.ReactNode, requiredPerm: string = "read") => {
    if (!user) return <Navigate to="/signin" replace />;
    if (!hasPermission(requiredPerm) || !isPathAllowedForRole(user.role, routePath)) {
      return <Navigate to={roleHomePath(user.role)} replace />;
    }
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
          user ? <Navigate to={roleHomePath(user.role)} replace /> : <LoginPage />
        }
      />

      {/* Primary Role-Scoped Lumera Routes */}
      <Route
        path="/dashboard"
        element={wrap(
          "/dashboard",
          "Overview",
          "Discharge encounters, risk summary, and weekly 50-patient outreach capacity",
          <OverviewPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/registration"
        element={wrap(
          "/registration",
          "Patient Registration & Intake",
          "Upload discharge CSV/PDF lists for a selected date, score new patients, and forward them to the weekly call list",
          <RegistrationPage selectedWeek={selectedWeek} onWeekChange={setSelectedWeek} />,
          "onboarding:write"
        )}
      />
      <Route
        path="/recovery"
        element={wrap(
          "/recovery",
          "Recovery & Worsening Tracker",
          "Who is coming, who is reporting, worsening post-discharge symptoms, and wearable sync state",
          <RecoveryMonitoringPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/agent-activity"
        element={wrap(
          "/agent-activity",
          "Clinical Proposals & Review",
          "Agentic care-coordination proposals, staff workload, and human clinician approval gates",
          <AgentActivityPage />
        )}
      />
      <Route
        path="/patients"
        element={wrap(
          "/patients",
          "Patients & AI Analysis",
          "Searchable synthetic discharge encounters, surgical/clinical risk categories, and grounded AI notes",
          <PatientsPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/call-list"
        element={wrap(
          "/call-list",
          "Priority Call List (P1 / P2 / P3)",
          "Resource-constrained 50-call weekly worklist with P1 urgent, P2 follow-up, and P3 standard-care tiers",
          <CallListPage selectedWeek={selectedWeek} initialTab="selected" />
        )}
      />
      <Route
        path="/risk-analytics"
        element={wrap(
          "/risk-analytics",
          "Risk Analytics",
          "Scenario-based readmissions averted estimation and operational risk band exploration",
          <InsightsPage selectedWeek={selectedWeek} initialTab="impact" />
        )}
      />
      <Route
        path="/fairness"
        element={wrap(
          "/fairness",
          "Fairness & Validation",
          "Subgroup calibration, ranking, and allocation audit across age, sex, and payer type",
          <FairnessPage />
        )}
      />
      <Route
        path="/model-info"
        element={wrap(
          "/model-info",
          "Model Information",
          "Frozen CatBoost verification, 7-model benchmarks, checksums, and live synthetic playground",
          <ModelLabPage />
        )}
      />
      <Route
        path="/connected-care"
        element={wrap(
          "/connected-care",
          "Connected Care",
          "Planned future Android and wearable longitudinal monitoring integration (not yet active)",
          <ConnectedCarePage />
        )}
      />

      {/* Secondary Operations & Governance Routes */}
      <Route
        path="/care-journey"
        element={wrap(
          "/care-journey",
          "Care Journey & Outcomes",
          "Guide each patient through review, staff assignment, outreach, and +1 outcome completion",
          <WorkflowPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/team-workload"
        element={wrap(
          "/team-workload",
          "Team Workload",
          "Balance outreach across two nurses and one pharmacist while respecting role boundaries",
          <StaffPage selectedWeek={selectedWeek} />
        )}
      />
      <Route
        path="/config"
        element={wrap(
          "/config",
          "Configuration & +1 Retraining",
          "Adjust weekly capacity, staff availability, and next-cohort shadow model retraining",
          <ConfigPage />
        )}
      />
      <Route
        path="/audit"
        element={wrap(
          "/audit",
          "Audit History",
          "Tamper-evident log of clinical reviews, assignments, outcomes, and configuration updates",
          <AuditPage />,
          "audit:read"
        )}
      />

      {/* Backward-compatible aliases */}
      <Route path="/priority-patients" element={<Navigate to="/call-list" replace />} />
      <Route path="/insights" element={<Navigate to="/risk-analytics" replace />} />
      <Route path="/impact" element={<Navigate to="/risk-analytics" replace />} />
      <Route path="/model-intelligence" element={<Navigate to="/model-info" replace />} />
      <Route path="/model-lab" element={<Navigate to="/model-info" replace />} />
      <Route path="/workflow" element={<Navigate to="/care-journey" replace />} />
      <Route path="/staff" element={<Navigate to="/team-workload" replace />} />
      <Route path="*" element={<Navigate to={user ? roleHomePath(user.role) : "/"} replace />} />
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
