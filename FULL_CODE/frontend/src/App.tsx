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
import { PatientsPage } from "./pages/PatientsPage";
import { WorkflowPage } from "./pages/WorkflowPage";
import { StaffPage } from "./pages/StaffPage";
import { ImpactPage } from "./pages/ImpactPage";
import { FairnessPage } from "./pages/FairnessPage";
import { ModelLabPage } from "./pages/ModelLabPage";
import { AuditPage, ConfigPage } from "./pages/ConfigAndAuditPages";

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
      <Route
        path="/"
        element={
          <AppShell title="Operations Overview" description="Weekly discharge volume, outreach capacity, and simulated workflow status" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <OverviewPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/call-list"
        element={
          <AppShell title="Monday Morning Call List" description="Resource-constrained 50-patient weekly outreach worklist (Operational vs Official modes)" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <CallListPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/patients"
        element={
          <AppShell title="Patient Registry" description="Searchable synthetic discharge encounters, calibrated risk scores, and CSV batch scoring" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <PatientsPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/workflow"
        element={
          <AppShell title="Care Workflow" description="Simulated intervention approvals, staff assignments, and outreach tracking" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <WorkflowPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/staff"
        element={
          <AppShell title="Staff & Workload" description="Role eligibility and workload across two nurses and one pharmacist" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <StaffPage selectedWeek={selectedWeek} />
          </AppShell>
        }
      />
      <Route
        path="/impact"
        element={
          hasPermission("impact:run") ? (
            <AppShell title="Impact Simulator" description="Scenario-based readmissions averted estimation (hypothetical assumptions)" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
              <ImpactPage selectedWeek={selectedWeek} />
            </AppShell>
          ) : (
            <Navigate to="/" replace />
          )
        }
      />
      <Route
        path="/fairness"
        element={
          <AppShell title="Fairness Observatory" description="Subgroup calibration, ranking, and allocation audit across age, sex, and payer type" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <FairnessPage />
          </AppShell>
        }
      />
      <Route
        path="/model-lab"
        element={
          <AppShell title="Model Laboratory" description="Jury verification, CatBoost benchmark history, checksums, and live synthetic playground" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <ModelLabPage />
          </AppShell>
        }
      />
      <Route
        path="/config"
        element={
          <AppShell title="Configuration & Surprise Challenge" description="Versioned capacity, waitlist, and staff availability settings" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
            <ConfigPage />
          </AppShell>
        }
      />
      <Route
        path="/audit"
        element={
          hasPermission("audit:read") ? (
            <AppShell title="Audit History" description="Tamper-evident SHA-256 hash-chained activity log" selectedWeek={selectedWeek} onWeekChange={setSelectedWeek}>
              <AuditPage />
            </AppShell>
          ) : (
            <Navigate to="/" replace />
          )
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
};

export const App: React.FC = () => (
  <QueryClientProvider client={queryClient}>
    <ToastProvider>
      <AuthProvider>
        <BrowserRouter>
          <AuthenticatedApp />
        </BrowserRouter>
      </AuthProvider>
    </ToastProvider>
  </QueryClientProvider>
);

export default App;
