import React, { useState } from "react";
import { NavLink } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ClipboardList,
  Users,
  GitPullRequest,
  UserCheck,
  TrendingUp,
  Scale,
  FlaskConical,
  Settings,
  ShieldCheck,
  LogOut,
  Menu,
} from "lucide-react";
import { apiRequest } from "../api/client";
import type { HealthResponse, WeekSummary } from "../api/types";
import { useAuth } from "../context/AuthContext";

interface AppShellProps {
  title: string;
  description: string;
  selectedWeek: string;
  onWeekChange: (wk: string) => void;
  actions?: React.ReactNode;
  children: React.ReactNode;
}

export const AppShell: React.FC<AppShellProps> = ({
  title,
  description,
  selectedWeek,
  onWeekChange,
  actions,
  children,
}) => {
  const { user, logout, hasPermission } = useAuth();
  const [navOpen, setNavOpen] = useState(false);

  const healthQ = useQuery({
    queryKey: ["health"],
    queryFn: () => apiRequest<HealthResponse>("/api/v1/health"),
    refetchInterval: 30000,
  });

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
  });

  const navItems = [
    { to: "/", label: "Overview", icon: Activity, perm: "read" },
    { to: "/call-list", label: "Monday Call List", icon: ClipboardList, perm: "read" },
    { to: "/patients", label: "Patient Registry", icon: Users, perm: "read" },
    { to: "/workflow", label: "Care Workflow", icon: GitPullRequest, perm: "read" },
    { to: "/staff", label: "Staff & Workload", icon: UserCheck, perm: "read" },
    { to: "/impact", label: "Impact Simulator", icon: TrendingUp, perm: "impact:run" },
    { to: "/fairness", label: "Fairness Observatory", icon: Scale, perm: "read" },
    { to: "/model-lab", label: "Model Laboratory", icon: FlaskConical, perm: "read" },
    { to: "/config", label: "Configuration", icon: Settings, perm: "read" },
    { to: "/audit", label: "Audit History", icon: ShieldCheck, perm: "audit:read" },
  ].filter((item) => hasPermission(item.perm));

  return (
    <div className="app-shell">
      <aside className={`sidebar ${navOpen ? "open" : ""}`} aria-label="Primary navigation">
        <div className="sidebar-brand">
          <div className="sidebar-brand-title">Chandrapuri District Hospital</div>
          <div className="sidebar-brand-sub">HC-03 Readmission Care Workbench</div>
        </div>
        <nav className="sidebar-nav">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                onClick={() => setNavOpen(false)}
              >
                <Icon size={15} aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
        <div className="sidebar-footer">
          <div>Synthetic Data Prototype (Offline)</div>
          <div className="mono" style={{ marginTop: 2 }}>
            Model: {healthQ.data?.model_version || "loading..."}
          </div>
        </div>
      </aside>

      <div className="main-area">
        <header className="topbar">
          <div className="topbar-left">
            <button
              type="button"
              className="btn btn-sm mobile-menu-btn"
              onClick={() => setNavOpen((o) => !o)}
              aria-label="Toggle navigation menu"
            >
              <Menu size={15} />
            </button>
            <label htmlFor="global-week-select" style={{ fontSize: 12, fontWeight: 600, color: "var(--text-secondary)" }}>
              Discharge Week:
            </label>
            <select
              id="global-week-select"
              className="select mono"
              value={selectedWeek}
              onChange={(e) => onWeekChange(e.target.value)}
            >
              {(weeksQ.data?.weeks || []).map((w) => (
                <option key={w.week} value={w.week}>
                  {w.week} ({w.n_unique_entities} pts)
                </option>
              ))}
            </select>
          </div>
          <div className="topbar-right">
            {healthQ.isError ? (
              <span className="badge badge-danger">Backend Offline</span>
            ) : (
              <span className="badge badge-ok">API Ready · {healthQ.data?.indexed_encounters ?? "..."} stays</span>
            )}
            <span className="badge badge-neutral">
              {user?.display_name} ({user?.role})
            </span>
            <button type="button" className="btn btn-sm" onClick={logout}>
              <LogOut size={13} /> Sign out
            </button>
          </div>
        </header>

        <div className="page-header">
          <div>
            <div style={{ fontSize: 11, color: "var(--text-muted)", marginBottom: 2 }}>
              HC-03 Care Coordination / {title}
            </div>
            <h1 className="page-title">{title}</h1>
            <p className="page-desc">{description}</p>
          </div>
          {actions && <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>{actions}</div>}
        </div>

        <main className="page-body">{children}</main>
      </div>
    </div>
  );
};
