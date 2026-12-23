/**
 * Token store & authentication lifecycle.
 *
 * Security tradeoff note:
 * Access token lives strictly in memory (never localStorage) to minimize XSS persistence.
 * Refresh token is stored in sessionStorage for cross-origin static SPA convenience and
 * rotated server-side with reuse detection. Production reverse-proxy deployments may
 * swap this to HttpOnly Secure SameSite cookies with zero view changes.
 */
import { API_BASE_URL, REFRESH_STORAGE_KEY } from "./config.js";
import { getState, setState } from "./store.js";

let accessToken = null;
let refreshPromise = null;

export function getAccessToken() {
  return accessToken;
}

export function getRefreshToken() {
  try {
    return sessionStorage.getItem(REFRESH_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setTokens({ access, refresh }) {
  if (access) accessToken = access;
  if (refresh) {
    try {
      sessionStorage.setItem(REFRESH_STORAGE_KEY, refresh);
    } catch {
      /* ignore quota errors */
    }
  }
}

export function clearSession() {
  accessToken = null;
  try {
    sessionStorage.removeItem(REFRESH_STORAGE_KEY);
  } catch {
    /* ignore */
  }
  setState({ user: null, unreadCount: 0, authReady: true });
}

/**
 * Single-flight silent refresh so parallel 401 calls share ONE token rotation request
 * (prevents false refresh-token reuse alerts).
 */
export async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;
  const refresh = getRefreshToken();
  if (!refresh) {
    clearSession();
    return null;
  }
  refreshPromise = (async () => {
    try {
      const res = await fetch(`${API_BASE_URL}/auth/refresh/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh }),
      });
      if (!res.ok) {
        clearSession();
        return null;
      }
      const json = await res.json();
      if (json?.success && json.data?.tokens) {
        setTokens(json.data.tokens);
        return json.data.tokens.access;
      }
      clearSession();
      return null;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

export async function bootstrapAuth() {
  if (getState().authReady && getAccessToken()) return getState().user;
  const refresh = getRefreshToken();
  if (!refresh) {
    setState({ user: null, authReady: true });
    return null;
  }
  const token = await refreshAccessToken();
  if (!token) return null;

  try {
    const res = await fetch(`${API_BASE_URL}/auth/me/`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      clearSession();
      return null;
    }
    const json = await res.json();
    const user = json?.data || null;
    setState({ user, authReady: true });
    return user;
  } catch {
    setState({ authReady: true });
    return null;
  }
}

export function isAuthenticated() {
  return Boolean(getState().user && getAccessToken());
}

export function hasRole(...roles) {
  const user = getState().user;
  return Boolean(user && roles.includes(user.role));
}

export function getCurrentUser() {
  return getState().user;
}

export async function logout() {
  const token = getAccessToken();
  const refresh = getRefreshToken();
  if (token) {
    try {
      await fetch(`${API_BASE_URL}/auth/logout/`, {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}` },
        body: JSON.stringify({ refresh: refresh || "" }),
      });
    } catch {
      /* proceed with local cleanup */
    }
  }
  clearSession();
}

export async function logoutAll() {
  const token = getAccessToken();
  if (token) {
    try {
      await fetch(`${API_BASE_URL}/auth/logout-all/`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
    } catch {
      /* proceed */
    }
  }
  clearSession();
}
