import { describe, it, expect, vi, beforeEach, afterEach } from "vitest";
import { render, screen, cleanup } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import App from "./App";
import { SimpleBars } from "./components/SimpleBars";
import { ConnectedCarePage } from "./pages/ConnectedCarePage";

describe("Lumera HC-03 Frontend Unit Tests", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    cleanup();
  });

  it("renders Lumera Botanical Light landing page without staff role cards", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: /Explore post-discharge risk through calibrated clinical intelligence/i })).toBeInTheDocument();
    expect(screen.getAllByText(/LUM/i).length).toBeGreaterThan(0);
    expect(screen.getAllByRole("button", { name: /Workspace|Enter Lumera/i }).length).toBeGreaterThan(0);
    expect(screen.queryByText(/Nurse Priya/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Enter Workbench as Role/i)).not.toBeInTheDocument();
  });

  it("renders SimpleBars with accessible list items and handles empty state", () => {
    const { rerender } = render(<SimpleBars items={[{ label: "Nurse outreach", value: 29 }]} />);
    expect(screen.getByText("Nurse outreach")).toBeInTheDocument();
    expect(screen.getByText("29")).toBeInTheDocument();

    rerender(<SimpleBars items={[]} />);
    expect(screen.getByText(/No records for selected cohort/i)).toBeInTheDocument();
  });

  it("renders ConnectedCarePage as Planned Integration without fabricated live readings", () => {
    render(<ConnectedCarePage />);
    expect(screen.getByText(/Planned Integration — Hardware Not Implemented Yet/i)).toBeInTheDocument();
    expect(screen.getByText(/Heart Rate/i)).toBeInTheDocument();
    expect(screen.getByText(/Blood Pressure/i)).toBeInTheDocument();
    expect(screen.getByText(/No Live Hardware Connected/i)).toBeInTheDocument();
  });
});
