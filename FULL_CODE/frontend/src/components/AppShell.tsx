import React, { useState } from "react";
import { NavLink } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Home,
  Users,
  HeartHandshake,
  UserCheck,
  BarChart3,
  Cpu,
  Settings,
  ShieldCheck,
  LogOut,
  Menu,
  Watch,
  Bot,
} from "lucide-react";
import { apiRequest } from "../api/client";
import type { HealthResponse, WeekSummary } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { BrandLogo } from "./VisualWidgets";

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

  const primaryNav = [
    { to: "/", label: "Home", icon: Home, perm: "read" },
    { to: "/priority-patients", label: "Priority patients", icon: Users, perm: "read" },
    { to: "/recovery-monitoring", label: "Recovery monitoring", icon: Watch, perm: "read" },
    { to: "/care-journey", label: "Care journey", icon: HeartHandshake, perm: "read" },
    { to: "/team-workload", label: "Team workload", icon: UserCheck, perm: "read" },
    { to: "/insights", label: "Insights", icon: BarChart3, perm: "read" },
  ].filter((item) => hasPermission(item.perm));

  const secondaryNav = [
    { to: "/agent-activity", label: "Agent activity", icon: Bot, perm: "read" },
    { to: "/model-intelligence", label: "Model intelligence", icon: Cpu, perm: "read" },
    { to: "/config", label: "Configuration", icon: Settings, perm: "read" },
    { to: "/audit", label: "Audit history", icon: ShieldCheck, perm: "audit:read" },
  ].filter((item) => hasPermission(item.perm));

  return (
    <div className="app-shell">
      <aside className={`sidebar ${navOpen ? "open" : ""}`} aria-label="Primary navigation">
        <div className="sidebar-brand">
          <BrandLogo />
          <div>
            <div className="sidebar-brand-title">Chandrapuri Hospital</div>
            <div className="sidebar-brand-sub">Care workbench</div>
          </div>
        </div>
        <nav className="sidebar-nav">
          <div className="nav-section-label">Care operations</div>
          {primaryNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                end={item.to === "/"}
                className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                onClick={() => setNavOpen(false)}
              >
                <Icon size={16} strokeWidth={1.6} aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}

          <div className="nav-section-label">Governance and ML</div>
          {secondaryNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                onClick={() => setNavOpen(false)}
              >
                <Icon size={16} strokeWidth={1.6} aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
        <div className="sidebar-footer">
          <div>Synthetic data prototype</div>
          <div className="mono" style={{ marginTop: 2 }}>
            {healthQ.data?.model_version || "loading..."}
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
            <label htmlFor="global-week-select" style={{ fontSize: 13, fontWeight: 500, color: "var(--ink-secondary)" }}>
              Discharge week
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
            <span style={{ display: "inline-flex", alignItems: "center", gap: 6, fontSize: 12.5, color: healthQ.isError ? "var(--danger)" : "var(--ink-secondary)" }}>
              <span style={{ width: 7, height: 7, borderRadius: 99, background: healthQ.isError ? "var(--danger)" : "var(--ok)" }} />
              {healthQ.isError ? "Backend offline" : `${healthQ.data?.indexed_encounters ?? "..."} discharges indexed`}
            </span>
            <span style={{ fontSize: 12.5, color: "var(--ink-muted)" }}>·</span>
            <span style={{ fontSize: 13, fontWeight: 500, color: "var(--ink-primary)" }}>
              {user?.display_name}
            </span>
            <button type="button" className="btn btn-sm" onClick={logout}>
              <LogOut size={13} /> Sign out
            </button>
          </div>
        </header>

        <div className="page-header">
          <div>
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
