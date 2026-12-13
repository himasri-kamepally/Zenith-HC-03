import { describe, it, expect, vi, beforeEach } from "vitest";
import { render, screen, fireEvent } from "@testing-library/react";
import "@testing-library/jest-dom/vitest";
import App from "./App";
import { SimpleBars } from "./components/SimpleBars";

describe("HC-03 Frontend Unit Tests", () => {
  beforeEach(() => {
    sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders synthetic-data login screen when unauthenticated", () => {
    render(<App />);
    expect(screen.getByRole("heading", { name: /Every Monday morning, 50 patients matter most/i })).toBeInTheDocument();
    expect(screen.getByText(/official synthetic hospital records/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Open Care Workbench/i })).toBeInTheDocument();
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
});
