import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import App from "./App";
import { SimpleBars } from "./components/SimpleBars";
import { RecoveryMonitoringPage } from "./pages/RecoveryMonitoringPage";
import { AgentActivityPage } from "./pages/AgentActivityPage";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { AuthProvider } from "./context/AuthContext";
import { ToastProvider } from "./context/ToastContext";

describe("HC-03 Frontend Unit Tests", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders synthetic-data login screen when unauthenticated", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: /Fifty outreach calls a week/i })).toBeInTheDocument();
    expect(screen.getAllByText(/Chandrapuri District Hospital/i).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /Open care workbench/i })).toBeInTheDocument();
  });

  it("renders SimpleBars with accessible list items and handles empty state", () => {
    const { rerender } = render(<SimpleBars items={[{ label: "Nurse outreach", value: 29 }]} />);
    expect(screen.getByText("Nurse outreach")).toBeInTheDocument();
    expect(screen.getByText("29")).toBeInTheDocument();

    rerender(<SimpleBars items={[]} />);
    expect(screen.getByText(/No records for selected cohort/i)).toBeInTheDocument();
  });

  it("allows changing demo role on login form", () => {
    render(<App />);
    const select = screen.getByLabelText(/Enter Workbench as Role/i) as HTMLSelectElement;
    fireEvent.change(select, { target: { value: "admin" } });
    expect(select.value).toBe("admin");
  });

  it("renders RecoveryMonitoringPage and AgentActivityPage cleanly", () => {
    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <AuthProvider>
          <ToastProvider>
            <RecoveryMonitoringPage selectedWeek="2025-11-24" />
            <AgentActivityPage />
          </ToastProvider>
        </AuthProvider>
      </QueryClientProvider>
    );
    expect(screen.getAllByText(/Enrolled patients/i).length).toBeGreaterThan(0);
    expect(screen.getByText(/Care Coordination Agent Execution Log/i)).toBeInTheDocument();
  });
});
