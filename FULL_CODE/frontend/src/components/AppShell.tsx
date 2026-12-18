import React, { useState } from "react";
import { NavLink, Link, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  ArrowUpRight,
  BarChart3,
  Bot,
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
import { isPathAllowedForRole, useAuth } from "../context/AuthContext";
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
  const navigate = useNavigate();
  const location = useLocation();
  const [navOpen, setNavOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);

  const flowStages = [
    {
      step: "1",
      label: "Intake & Sync",
      to: "/registration",
      activePaths: ["/registration"],
      allowed: hasPermission("onboarding:write") && isPathAllowedForRole(user?.role, "/registration"),
    },
    {
      step: "2",
      label: "AI Risk & Surgical Tier",
      to: "/patients",
      activePaths: ["/patients", "/dashboard"],
      allowed: isPathAllowedForRole(user?.role, "/patients") || isPathAllowedForRole(user?.role, "/dashboard"),
    },
    {
      step: "3",
      label: "Top-50 Call List (P1/P2/P3)",
      to: "/call-list",
      activePaths: ["/call-list"],
      allowed: isPathAllowedForRole(user?.role, "/call-list"),
    },
    {
      step: "4",
      label: "Call Remarks & Recovery",
      to: "/recovery",
      activePaths: ["/recovery", "/care-journey", "/agent-activity", "/config"],
      allowed: isPathAllowedForRole(user?.role, "/recovery") || isPathAllowedForRole(user?.role, "/care-journey"),
    },
  ];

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
    { to: "/registration", label: "Registration & PDF", icon: UserPlus, perm: "onboarding:write" },
    { to: "/patients", label: "Patients & AI Notes", icon: Users, perm: "read" },
    { to: "/call-list", label: "Priority Call List", icon: ClipboardList, perm: "read" },
    { to: "/recovery", label: "Recovery & Worsening", icon: Activity, perm: "read" },
    { to: "/agent-activity", label: "Clinical Proposals", icon: Bot, perm: "read" },
    { to: "/risk-analytics", label: "Risk Analytics", icon: BarChart3, perm: "read" },
    { to: "/fairness", label: "Fairness & Validation", icon: Scale, perm: "read" },
    { to: "/model-info", label: "Model Information", icon: Cpu, perm: "read" },
    { to: "/connected-care", label: "Connected Care", icon: Smartphone, perm: "read" },
  ].filter((item) => hasPermission(item.perm) && isPathAllowedForRole(user?.role, item.to));

  const secondaryNav = [
    { to: "/care-journey", label: "Care Journey & +1", icon: HeartHandshake, perm: "read" },
    { to: "/team-workload", label: "Team Workload", icon: UserCheck, perm: "read" },
    { to: "/config", label: "Config & +1 Retrain", icon: Settings, perm: "read" },
    { to: "/audit", label: "Audit History", icon: ShieldCheck, perm: "audit:read" },
  ].filter((item) => hasPermission(item.perm) && isPathAllowedForRole(user?.role, item.to));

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
          {secondaryNav.length > 0 && (
            <>
              <div className="nav-section-label" style={{ marginTop: 10 }}>
                {collapsed ? "Ops" : "Role Operations"}
              </div>
              {secondaryNav.map((item) => {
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
            </>
          )}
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
              value={selectedWeek}
              onChange={(e) => onWeekChange(e.target.value)}
            >
              {(weeksQ.data?.weeks || []).slice().reverse().map((w) => (
                <option key={w.week} value={w.week}>
                  {w.week} ({w.n_unique_entities} pts)
                </option>
              ))}
            </select>
          </div>

          <div className="topbar-right">
            <span className={`badge ${user?.offlineMode || healthQ.isError ? "badge-warn" : "badge-teal"}`} style={{ fontWeight: 500 }}>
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
            <span
              className="badge badge-neutral mono"
              title={`Signed in as ${user?.display_name || "Staff"} (${user?.role || "unknown"})`}
              style={{ fontSize: 12, padding: "5px 10px" }}
            >
              {user?.display_name || user?.username} · {user?.role?.replace("_", " ")}
            </span>
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                logout();
                navigate("/signin");
              }}
            >
              <LogOut size={13} /> Sign out
            </button>
          </div>
        </header>

        <div className="page-header" style={{ paddingBottom: 10 }}>
          <div>
            <h1 className="page-title">{title}</h1>
            <p className="page-desc">{description}</p>
          </div>
          {actions && <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>{actions}</div>}
        </div>

        {/* Unified Connected Care Flow Stepper */}
        <div
          style={{
            margin: "0 24px 12px",
            padding: "8px 14px",
            borderRadius: "var(--radius)",
            background: "rgba(255, 255, 255, 0.72)",
            border: "1px solid var(--hairline)",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 8,
            flexWrap: "wrap",
          }}
        >
          <span className="mono" style={{ fontSize: 10.5, fontWeight: 700, color: "var(--moss)", letterSpacing: "0.06em" }}>
            CARE FLOW · {selectedWeek}
          </span>
          <div style={{ display: "flex", alignItems: "center", gap: 6, flexWrap: "wrap" }}>
            {flowStages.map((st, i) => {
              const active = st.activePaths.includes(location.pathname);
              const pill = (
                <span
                  key={st.step}
                  style={{
                    display: "inline-flex",
                    alignItems: "center",
                    gap: 5,
                    padding: "4px 10px",
                    borderRadius: 99,
                    fontSize: 11.5,
                    fontWeight: active ? 700 : 500,
                    background: active ? "var(--moss)" : st.allowed ? "var(--apple-surface-subtle)" : "transparent",
                    color: active ? "#fff" : st.allowed ? "var(--soot)" : "var(--ink-muted)",
                    border: active ? "1px solid var(--moss)" : "1px solid var(--hairline)",
                    textDecoration: "none",
                  }}
                >
                  <span className="mono" style={{ fontSize: 10.5 }}>{st.step}.</span>
                  {st.label}
                </span>
              );
              return (
                <React.Fragment key={st.step}>
                  {i > 0 && <span style={{ color: "var(--ink-muted)", fontSize: 12 }}>→</span>}
                  {st.allowed && !active ? (
                    <Link to={st.to} style={{ textDecoration: "none" }}>
                      {pill}
                    </Link>
                  ) : (
                    pill
                  )}
                </React.Fragment>
              );
            })}
          </div>
        </div>

        <main className="page-body page-enter">{children}</main>
      </div>
    </div>
  );
};
