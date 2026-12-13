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
} from "lucide-react";
import { apiRequest } from "../api/client";
import type { HealthResponse, WeekSummary } from "../api/types";
import { useAuth } from "../context/AuthContext";
import { BlurReveal } from "./reactbits/MotionPrimitives";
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
    { to: "/priority-patients", label: "Priority Patients", icon: Users, perm: "read" },
    { to: "/care-journey", label: "Care Journey", icon: HeartHandshake, perm: "read" },
    { to: "/team-workload", label: "Team Workload", icon: UserCheck, perm: "read" },
    { to: "/insights", label: "Insights", icon: BarChart3, perm: "read" },
  ].filter((item) => hasPermission(item.perm));

  const secondaryNav = [
    { to: "/model-intelligence", label: "Model Intelligence", icon: Cpu, perm: "read" },
    { to: "/config", label: "Configuration", icon: Settings, perm: "read" },
    { to: "/audit", label: "Audit History", icon: ShieldCheck, perm: "audit:read" },
  ].filter((item) => hasPermission(item.perm));

  return (
    <div className="app-shell">
      <aside className={`sidebar ${navOpen ? "open" : ""}`} aria-label="Primary navigation">
        <div className="sidebar-brand" style={{ display: "flex", alignItems: "center", gap: 11 }}>
          <BrandLogo />
          <div>
            <div className="sidebar-brand-title">Chandrapuri Hospital</div>
            <div className="sidebar-brand-sub">HC-03 Care Workbench</div>
          </div>
        </div>
        <nav className="sidebar-nav">
          <div className="nav-section-label">Care Operations</div>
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
                <Icon size={16} aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}

          <div className="nav-section-label" style={{ marginTop: 8 }}>
            Governance &amp; ML
          </div>
          {secondaryNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                onClick={() => setNavOpen(false)}
              >
                <Icon size={16} aria-hidden="true" />
                <span>{item.label}</span>
              </NavLink>
            );
          })}
        </nav>
        <div className="sidebar-footer">
          <div>Offline Synthetic Prototype</div>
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
            <label htmlFor="global-week-select" style={{ fontSize: 12.5, fontWeight: 600, color: "var(--text-secondary)" }}>
              Discharge Week
            </label>
            <select
              id="global-week-select"
              className="select mono"
              value={selectedWeek}
              onChange={(e) => onWeekChange(e.target.value)}
            >
              {(weeksQ.data?.weeks || []).map((w) => (
                <option key={w.week} value={w.week}>
                  {w.week} ({w.n_unique_entities} patients)
                </option>
              ))}
            </select>
          </div>
          <div className="topbar-right">
            {healthQ.isError ? (
              <span className="badge badge-danger">System Offline</span>
            ) : (
              <span className="badge badge-ok">
                Local Engine Ready · {healthQ.data?.indexed_encounters ?? "..."} discharges
              </span>
            )}
            <span className="badge badge-neutral">
              {user?.display_name}
            </span>
            <button type="button" className="btn btn-sm" onClick={logout}>
              <LogOut size={13} /> Sign out
            </button>
          </div>
        </header>

        <div className="page-header">
          <BlurReveal key={title}>
            <h1 className="page-title">{title}</h1>
            <p className="page-desc">{description}</p>
          </BlurReveal>
          {actions && <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>{actions}</div>}
        </div>

        <main className="page-body">{children}</main>
      </div>
    </div>
  );
};
