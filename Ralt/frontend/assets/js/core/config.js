/**
 * HireHub Frontend Configuration.
 * Resolves API base URL automatically for local dev or Nginx reverse-proxy prod.
 */
const isLocalStatic =
  window.location.hostname === "127.0.0.1" || window.location.hostname === "localhost";

export const API_BASE_URL =
  window.__HIREHUB_API_URL__ ||
  (isLocalStatic && window.location.port !== "8000" && window.location.port !== ""
    ? `http://${window.location.hostname}:8000/api/v1`
    : `${window.location.origin}/api/v1`);

export const API_ORIGIN = new URL(API_BASE_URL, window.location.origin).origin;
export const MASTER_CACHE_KEY = "hirehub_masters_v1";
export const MASTER_CACHE_TTL_MS = 10 * 60 * 1000;
export const THEME_STORAGE_KEY = "hirehub_theme";
export const REFRESH_STORAGE_KEY = "hirehub_refresh_token";
