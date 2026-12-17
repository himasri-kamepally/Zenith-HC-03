import React, { useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { apiRequest } from "./api/client";
import type { WeekSummary } from "./api/types";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";
import { AppShell } from "./components/AppShell";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { CallListPage } from "./pages/CallListPage";
import { WorkflowPage } from "./pages/WorkflowPage";
import { StaffPage } from "./pages/StaffPage";
import { InsightsPage } from "./pages/InsightsPage";
import { ModelLabPage } from "./pages/ModelLabPage";
import { AuditPage, ConfigPage } from "./pages/ConfigAndAuditPages";
import { RecoveryMonitoringPage } from "./pages/RecoveryMonitoringPage";
import { AgentActivityPage } from "./pages/AgentActivityPage";
import { AddPatientsPage } from "./pages/AddPatientsPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 15_000 },
  },
});

const AuthenticatedApp: React.FC = () => {
  const { user, hasPermission } = useAuth();
  const [selectedWeek, setSelectedWeek] = useState("2025-11-24");

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
    enabled: Boolean(user),
  });

  useEffect(() => {
    const wks = weeksQ.data?.weeks;
    if (wks && wks.length > 0 && !wks.some((w) => w.week === selectedWeek)) {
      setSelectedWeek(wks[wks.length - 1].week);
    }
  }, [weeksQ.data, selectedWeek]);

  if (!user) {
    return <LoginPage />;
  }

  return (
    <Routes>
      {/* 5 Primary Destinations */}
      <Route
        path="/"
        element={
          <AppShell title="Weekly care plan" description="Hospital discharge volume, 50-patient outreach readiness, and priority actions" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <OverviewPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/add-patients"
        element={
          <AppShell title="Add & import patients" description="Register individual discharges, map and validate CSV/Excel files, or submit via authenticated HIS API" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <AddPatientsPage onWeekSelect={setSelectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/priority-patients"
        element={
          <AppShell title="Priority patients" description="Review who is prioritized for outreach, why they were selected, and inspect all discharged patients" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <CallListPage selectedWeek={selectedWeek} initialTab="selected" />
          </AppShell>
        }
      />
      <Route
        path="/care-journey"
        element={
          <AppShell title="Care journey" description="Guide each patient through review, staff assignment, outreach, and completion" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <WorkflowPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/team-workload"
        element={
          <AppShell title="Team workload" description="Balance outreach across our two nurses and one pharmacist while respecting role boundaries" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <StaffPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/insights"
        element={
          <AppShell title="Insights" description="Understand potential program impact and check fairness across patient groups" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <InsightsPage selectedWeek={selectedWeek} initialTab="impact" />
          </AppShell>
        }
      />

      {/* 3 Secondary Governance & ML Destinations */}
      <Route
        path="/recovery-monitoring"
        element={
          <AppShell title="Recovery monitoring" description="Enroll discharged patients, inspect wearable timelines, and review agent-proposed outreach adjustments" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <RecoveryMonitoringPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/agent-activity"
        element={
          <AppShell title="Agent activity" description="Inspect persisted orchestration tasks, typed tool executions, approval gates, and replanning events" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <AgentActivityPage />
          </AppShell>
        }
      />
      <Route
        path="/model-intelligence"
        element={
          <AppShell title="Model intelligence" description="Technical verification, 7-model benchmarks, calibration evidence, and live offline inference" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <ModelLabPage />
          </AppShell>
        }
      />
      <Route
        path="/config"
        element={
          <AppShell title="Configuration" description="Adjust weekly outreach capacity, reserve waitlist size, and team availability" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <ConfigPage />
          </AppShell>
        }
      />
      <Route
        path="/audit"
        element={
          hasPermission("audit:read") ? (
            <AppShell title="Audit History" description="Tamper-evident log of clinical reviews, assignments, and configuration updates" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
              <AuditPage />
            </AppShell>
          ) : (
            <Navigate to="/" replace />
          )
        }
      />

      {/* Backward-compatible route aliases */}
      <Route
        path="/call-list"
        element={
          <AppShell title="Priority Patients" description="Review who is prioritized for outreach, why they were selected, and inspect all discharged patients" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <CallListPage selectedWeek={selectedWeek} initialTab="selected" />
          </AppShell>
        }
      />
      <Route
        path="/patients"
        element={
          <AppShell title="Priority Patients" description="Review who is prioritized for outreach, why they were selected, and inspect all discharged patients" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <CallListPage selectedWeek={selectedWeek} initialTab="registry" />
          </AppShell>
        }
      />
      <Route path="/workflow" element={<Navigate to="/care-journey" replace />} />
      <Route path="/staff" element={<Navigate to="/team-workload" replace />} />
      <Route path="/impact" element={<Navigate to="/insights" replace />} />
      <Route
        path="/fairness"
        element={
          <AppShell title="Insights" description="Understand potential program impact and check fairness across patient groups" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <InsightsPage selectedWeek={selectedWeek} initialTab="fairness" />
          </AppShell>
        }
      />
      <Route path="/model-lab" element={<Navigate to="/model-intelligence" replace />} />
      <Route path="*" element={<Navigate to="/" replace />} />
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
