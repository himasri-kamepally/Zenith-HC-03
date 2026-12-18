import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import {
  apiRequest,
  clearStoredSession,
  getStoredToken,
  getStoredUserJson,
  registerUnauthorizedHandler,
  setStoredSession,
} from "../api/client";
import type { AuthUser, LoginResponse } from "../api/types";

const OFFLINE_ROLE_DIRECTORY: Record<string, Omit<AuthUser, "offlineMode">> = {
  registrar1: {
    username: "registrar1",
    display_name: "Meera (Registration Officer)",
    role: "registration_officer",
    permissions: ["read", "onboarding:write", "documents:read", "documents:write", "enrollment:manage"],
  },
  coordinator: {
    username: "coordinator",
    display_name: "Maya (Care Coordinator)",
    role: "care_coordinator",
    permissions: ["read", "worklist:write", "workflow:write", "staff:assign", "impact:run", "onboarding:write", "documents:read", "documents:write", "enrollment:manage"],
  },
  nurse1: {
    username: "nurse1",
    display_name: "Nurse Priya (Nurse-1)",
    role: "nurse",
    permissions: ["read", "worklist:write", "workflow:write", "intervention:complete", "documents:read"],
  },
  pharmacist1: {
    username: "pharmacist1",
    display_name: "Dr. Arjun (Pharmacist-1)",
    role: "pharmacist",
    permissions: ["read", "worklist:write", "workflow:write", "intervention:approve", "intervention:complete", "documents:read"],
  },
  reviewer: {
    username: "reviewer",
    display_name: "Dr. Rao (Clinical Reviewer)",
    role: "clinical_reviewer",
    permissions: ["read", "workflow:write", "intervention:approve", "worklist:approve", "audit:read", "onboarding:write", "documents:read", "documents:write", "enrollment:manage"],
  },
  admin: {
    username: "admin",
    display_name: "System Admin",
    role: "admin",
    permissions: [
      "read", "worklist:write", "worklist:approve", "workflow:write",
      "staff:assign", "intervention:approve", "intervention:complete",
      "config:write", "audit:read", "demo:reset", "impact:run",
      "onboarding:write", "documents:read", "documents:write", "enrollment:manage",
    ],
  },
};

export const ROLE_HOME_PATH: Record<string, string> = {
  registration_officer: "/registration",
  care_coordinator: "/dashboard",
  nurse: "/call-list",
  pharmacist: "/care-journey",
  clinical_reviewer: "/agent-activity",
  admin: "/config",
};

export const ROLE_ALLOWED_PATHS: Record<string, string[]> = {
  registration_officer: ["/registration", "/patients"],
  care_coordinator: [
    "/dashboard",
    "/registration",
    "/patients",
    "/call-list",
    "/recovery",
    "/agent-activity",
    "/care-journey",
    "/team-workload",
    "/risk-analytics",
    "/connected-care",
  ],
  nurse: ["/call-list", "/recovery", "/care-journey", "/patients"],
  pharmacist: ["/care-journey", "/call-list", "/agent-activity", "/patients"],
  clinical_reviewer: ["/agent-activity", "/call-list", "/recovery", "/care-journey", "/patients", "/fairness", "/audit"],
  admin: ["/config", "/team-workload", "/audit", "/fairness", "/model-info", "/dashboard", "/agent-activity", "/recovery", "/connected-care"],
};

export function isPathAllowedForRole(role: string | undefined | null, path: string): boolean {
  if (!role) return false;
  const allowed = ROLE_ALLOWED_PATHS[role];
  if (!allowed) return path === "/dashboard";
  return allowed.includes(path);
}

export function roleHomePath(role?: string | null): string {
  return (role && ROLE_HOME_PATH[role]) || "/dashboard";
}

interface AuthCtx {
  user: AuthUser | null;
  login: (username: string, password: string) => Promise<AuthUser>;
  demoLogin: (username: string) => Promise<AuthUser>;
  enterOfflineRole: (username: string) => void;
  logout: () => void;
  hasPermission: (perm: string) => boolean;
}

const AuthContext = createContext<AuthCtx | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<AuthUser | null>(() => {
    const raw = getStoredUserJson();
    if (!raw || !getStoredToken()) return null;
    try {
      return JSON.parse(raw) as AuthUser;
    } catch {
      return null;
    }
  });

  const logout = useCallback(() => {
    clearStoredSession();
    setUser(null);
  }, []);

  useEffect(() => {
    registerUnauthorizedHandler(logout);
  }, [logout]);

  const login = useCallback(async (username: string, password: string) => {
    const res = await apiRequest<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    const u: AuthUser = {
      username: res.username,
      display_name: res.display_name,
      role: res.role,
      permissions: res.permissions,
      offlineMode: false,
    };
    setStoredSession(res.access_token, JSON.stringify(u));
    setUser(u);
    return u;
  }, []);

  const demoLogin = useCallback(async (username: string) => {
    const res = await apiRequest<LoginResponse>("/api/v1/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ username }),
    });
    const u: AuthUser = {
      username: res.username,
      display_name: res.display_name,
      role: res.role,
      permissions: res.permissions,
      offlineMode: false,
    };
    setStoredSession(res.access_token, JSON.stringify(u));
    setUser(u);
    return u;
  }, []);

  const enterOfflineRole = useCallback((username: string) => {
    const base = OFFLINE_ROLE_DIRECTORY[username] || OFFLINE_ROLE_DIRECTORY.coordinator;
    const u: AuthUser = { ...base, offlineMode: true };
    setStoredSession("offline-readonly-session", JSON.stringify(u));
    setUser(u);
  }, []);

  const hasPermission = useCallback(
    (perm: string) => Boolean(user?.permissions?.includes(perm)),
    [user]
  );

  return (
    <AuthContext.Provider value={{ user, login, demoLogin, enterOfflineRole, logout, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthCtx {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
