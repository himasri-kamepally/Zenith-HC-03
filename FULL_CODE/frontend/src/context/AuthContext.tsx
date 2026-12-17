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

interface AuthCtx {
  user: AuthUser | null;
  login: (username: string, password: string) => Promise<void>;
  demoLogin: (username: string) => Promise<void>;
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

  const _storeSessionFromResponse = (res: LoginResponse) => {
    const u: AuthUser = {
      username: res.username,
      display_name: res.display_name,
      role: res.role,
      permissions: res.permissions,
    };
    setStoredSession(res.access_token, JSON.stringify(u));
    setUser(u);
  };

  const login = useCallback(async (username: string, password: string) => {
    const res = await apiRequest<LoginResponse>("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({ username, password }),
    });
    _storeSessionFromResponse(res);
  }, []);

  const demoLogin = useCallback(async (username: string) => {
    const res = await apiRequest<LoginResponse>("/api/v1/auth/demo-login", {
      method: "POST",
      body: JSON.stringify({ username, password: "" }),
    });
    _storeSessionFromResponse(res);
  }, []);

  const hasPermission = useCallback(
    (perm: string) => Boolean(user?.permissions?.includes(perm)),
    [user]
  );

  return (
    <AuthContext.Provider value={{ user, login, demoLogin, logout, hasPermission }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthCtx {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
