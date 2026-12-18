export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

const TOKEN_KEY = "h3_access_token";
const USER_KEY = "h3_user_info";

export function getStoredToken(): string | null {
  return sessionStorage.getItem(TOKEN_KEY);
}

export function setStoredSession(token: string, userJson: string): void {
  sessionStorage.setItem(TOKEN_KEY, token);
  sessionStorage.setItem(USER_KEY, userJson);
}

export function clearStoredSession(): void {
  sessionStorage.removeItem(TOKEN_KEY);
  sessionStorage.removeItem(USER_KEY);
}

export function getStoredUserJson(): string | null {
  return sessionStorage.getItem(USER_KEY);
}

let onUnauthorized: (() => void) | null = null;
export function registerUnauthorizedHandler(fn: () => void): void {
  onUnauthorized = fn;
}

export async function apiRequest<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }

  let res: Response;
  try {
    res = await fetch(path, { ...options, headers });
  } catch {
    throw new ApiError(0, "Backend unavailable. Ensure local FastAPI server is running on 127.0.0.1:8000.");
  }

  if (res.status === 401 && path !== "/api/v1/auth/login") {
    clearStoredSession();
    onUnauthorized?.();
  }

  if (!res.ok) {
    let detail = res.status >= 500
      ? `Backend unavailable (HTTP ${res.status}). Start the FastAPI server on 127.0.0.1:8000.`
      : `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      detail = errBody.detail || errBody.error || detail;
    } catch {
      // ignore non-JSON error (e.g. Vite proxy 500 when backend is offline)
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export async function downloadBlob(path: string, filename: string): Promise<void> {
  const token = getStoredToken();
  const headers = new Headers();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const res = await fetch(path, { headers });
  if (!res.ok) {
    throw new ApiError(res.status, `Export failed (${res.status})`);
  }
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
