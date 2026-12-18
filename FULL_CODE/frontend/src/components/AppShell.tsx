import React, { useState } from "react";
import { Link, NavLink, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowUpRight,
  BarChart3,
  ClipboardList,
  Cpu,
  HeartHandshake,
  Home,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Scale,
  Settings,
  ShieldCheck,
  Smartphone,
  UserCheck,
  UserPlus,
  Users,
} from "lucide-react";
import { apiRequest } from "../api/client";
import type { HealthResponse, WeekSummary } from "../api/types";
import { roleHomePath, useAuth } from "../context/AuthContext";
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
  const { user, demoLogin, enterOfflineRole, logout, hasPermission } = useAuth();
  const navigate = useNavigate();
  const [navOpen, setNavOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  const healthQ = useQuery({
    queryKey: ["health"],
    queryFn: () => apiRequest<HealthResponse>("/api/v1/health"),
    refetchInterval: 30000,
    enabled: !user?.offlineMode,
  });

  const weeksQ = useQuery({
    queryKey: ["weeks"],
    queryFn: () => apiRequest<{ weeks: WeekSummary[] }>("/api/v1/weeks"),
    enabled: !user?.offlineMode,
  });

  const primaryNav = [
    { to: "/dashboard", label: "Overview", icon: Home, perm: "read" },
    { to: "/registration", label: "Registration & PDF", icon: UserPlus, perm: "workflow:write" },
    { to: "/patients", label: "Patients", icon: Users, perm: "read" },
    { to: "/call-list", label: "Priority Call List", icon: ClipboardList, perm: "read" },
    { to: "/recovery", label: "Recovery Monitoring", icon: Activity, perm: "read" },
    { to: "/risk-analytics", label: "Risk Analytics", icon: BarChart3, perm: "read" },
    { to: "/fairness", label: "Fairness & Validation", icon: Scale, perm: "read" },
    { to: "/model-info", label: "Model Information", icon: Cpu, perm: "read" },
    { to: "/connected-care", label: "Connected Care", icon: Smartphone, perm: "read" },
  ].filter((item) => hasPermission(item.perm));

  const secondaryNav = [
    { to: "/care-journey", label: "Care Journey", icon: HeartHandshake, perm: "read" },
    { to: "/team-workload", label: "Team Workload", icon: UserCheck, perm: "read" },
    { to: "/config", label: "Configuration", icon: Settings, perm: "read" },
    { to: "/audit", label: "Audit History", icon: ShieldCheck, perm: "audit:read" },
  ].filter((item) => hasPermission(item.perm));

  return (
    <div className="app-shell">
      {navOpen && (
        <div
          onClick={() => setNavOpen(false)}
          aria-hidden="true"
          style={{ position: "fixed", inset: 0, background: "rgba(13, 27, 42, 0.45)", zIndex: 45 }}
        />
      )}
      <aside
        className={`sidebar ${collapsed ? "collapsed" : ""} ${navOpen ? "open" : ""}`}
        aria-label="Primary navigation"
      >
        <div className="sidebar-brand">
          <div style={{ display: "flex", alignItems: "center", gap: 11, minWidth: 0 }}>
            <BrandLogo size={30} />
            {!collapsed && (
              <div style={{ overflow: "hidden" }}>
                <div className="sidebar-brand-title">Lumera</div>
                <div className="sidebar-brand-sub">Care Intelligence</div>
              </div>
            )}
          </div>
          <button
            type="button"
            className="sidebar-collapse-btn"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <PanelLeftOpen size={15} /> : <PanelLeftClose size={15} />}
          </button>
        </div>

        <nav className="sidebar-nav">
          <div className="nav-section-label">{collapsed ? "Core" : "Platform"}</div>
          {primaryNav.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                className={({ isActive }) => `nav-link ${isActive ? "active" : ""}`}
                onClick={() => setNavOpen(false)}
                title={collapsed ? item.label : undefined}
                aria-label={item.label}
              >
                <Icon size={17} strokeWidth={1.7} aria-hidden="true" />
                {!collapsed && <span>{item.label}</span>}
              </NavLink>
            );
          })}
        </nav>

        <div className="sidebar-footer">
          <Link
            to="/landing"
            title="View Lumera landing overview"
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: collapsed ? "center" : "flex-start",
              gap: 6,
              color: "var(--moss)",
              textDecoration: "none",
              fontWeight: 500,
              marginBottom: collapsed ? 0 : 8,
            }}
          >
            <Activity size={14} />
            {!collapsed && <span>Landing Overview</span>}
            {!collapsed && <ArrowUpRight size={13} />}
          </Link>
          {!collapsed && (
            <>
              <div>Synthetic data prototype</div>
              <div className="mono" style={{ marginTop: 2 }}>
                {user?.offlineMode ? "Offline preview" : healthQ.data?.model_version || "loading..."}
              </div>
            </>
          )}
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
              style={{ height: 34 }}
              value={selectedWeek}
              onChange={(e) => onWeekChange(e.target.value)}
            >
              {(weeksQ.data?.weeks || []).map((w) => (
                <option key={w.week} value={w.week}>
                  {w.week} ({w.n_encounters} enc · {w.n_unique_entities} pts)
                </option>
              ))}
            </select>
          </div>

          <div className="topbar-right" style={{ alignItems: "center" }}>
            <span className={`badge ${user?.offlineMode || healthQ.isError ? "badge-warn" : "badge-teal"}`} style={{ fontWeight: 500, height: 34, display: "inline-flex", alignItems: "center" }}>
              <span
                style={{
                  width: 6,
                  height: 6,
                  borderRadius: 99,
                  background: user?.offlineMode || healthQ.isError ? "var(--warn)" : "var(--sage)",
                }}
              />
              {user?.offlineMode
                ? "Offline Preview (No Backend)"
                : healthQ.isError
                ? "Backend offline"
                : `${healthQ.data?.indexed_encounters ?? "..."} discharges indexed`}
            </span>
            <select
              aria-label="Switch workspace role"
              className="select"
              style={{ fontSize: 12.5, height: 34 }}
              value={user?.username || "coordinator"}
              onChange={async (e) => {
                const nextUsername = e.target.value;
                if (user?.offlineMode) {
                  enterOfflineRole(nextUsername);
                  return;
                }
                try {
                  const nextUser = await demoLogin(nextUsername);
                  navigate(roleHomePath(nextUser.role));
                } catch {
                  // Ignore if backend unavailable
                }
              }}
            >
              <option value="coordinator">Maya (Coordinator / Reg)</option>
              <option value="nurse1">Nurse Priya (Nurse)</option>
              <option value="pharmacist1">Dr. Arjun (Pharmacist)</option>
              <option value="reviewer">Dr. Rao (Reviewer)</option>
              <option value="admin">System Admin</option>
            </select>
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

        <main className="page-body page-enter">{children}</main>
      </div>
    </div>
  );
};
