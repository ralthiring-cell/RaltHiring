/**
 * RALT Hiring API client wrapping fetch with:
 * - Standard {success, data, meta} envelope unwrapping
 * - Typed ApiError with {code, message, details, status}
 * - Automatic Bearer auth header + single silent 401 refresh retry
 * - AbortController signal forwarding
 * - LocalStorage master-data caching
 */
import { getAccessToken, refreshAccessToken } from "./auth.js";
import { API_BASE_URL, MASTER_CACHE_KEY, MASTER_CACHE_TTL_MS } from "./config.js";

export class ApiError extends Error {
  constructor(message, { code = "API_ERROR", status = 0, details = [], requestId = null } = {}) {
    super(message);
    this.name = "ApiError";
    this.code = code;
    this.status = status;
    this.details = details;
    this.requestId = requestId;
  }

  getFieldErrors() {
    const map = {};
    for (const item of this.details || []) {
      if (item.field) map[item.field] = item.message;
    }
    return map;
  }
}

async function rawFetch(path, { method = "GET", body = null, headers = {}, signal, skipAuth = false } = {}, isRetry = false) {
  const url = path.startsWith("http") ? path : `${API_BASE_URL}${path.startsWith("/") ? "" : "/"}${path}`;
  const reqHeaders = { ...headers };
  const isFormData = body instanceof FormData;

  if (body !== null && !isFormData && !reqHeaders["Content-Type"]) {
    reqHeaders["Content-Type"] = "application/json";
  }

  if (!skipAuth) {
    const token = getAccessToken();
    if (token) reqHeaders.Authorization = `Bearer ${token}`;
  }

  const res = await fetch(url, {
    method,
    headers: reqHeaders,
    body: body === null ? undefined : isFormData ? body : JSON.stringify(body),
    signal,
  });

  if (res.status === 401 && !skipAuth && !isRetry && !path.includes("/auth/")) {
    const newAccess = await refreshAccessToken();
    if (newAccess) {
      return rawFetch(path, { method, body, headers, signal, skipAuth }, true);
    }
  }

  const contentType = res.headers.get("content-type") || "";
  if (!contentType.includes("application/json")) {
    if (!res.ok) throw new ApiError(`Request failed (${res.status}).`, { status: res.status });
    return res;
  }

  const json = await res.json();
  if (!res.ok || json?.success === false) {
    const err = json?.error || {};
    throw new ApiError(err.message || `Request failed (${res.status}).`, {
      code: err.code || "API_ERROR",
      status: res.status,
      details: err.details || [],
      requestId: err.request_id || null,
    });
  }

  return { data: json.data, meta: json.meta || {} };
}

export const api = {
  get: (path, opts = {}) => rawFetch(path, { ...opts, method: "GET" }),
  post: (path, body = {}, opts = {}) => rawFetch(path, { ...opts, method: "POST", body }),
  patch: (path, body = {}, opts = {}) => rawFetch(path, { ...opts, method: "PATCH", body }),
  delete: (path, opts = {}) => rawFetch(path, { ...opts, method: "DELETE" }),
  upload: (path, formData, opts = {}) => rawFetch(path, { ...opts, method: "POST", body: formData }),
  async downloadBlob(path) {
    const res = await rawFetch(path, { method: "GET" });
    if (res instanceof Response) return res.blob();
    throw new ApiError("Expected file download response.");
  },
};

export async function getMastersCached() {
  try {
    const raw = localStorage.getItem(MASTER_CACHE_KEY);
    if (raw) {
      const parsed = JSON.parse(raw);
      if (Date.now() - parsed.ts < MASTER_CACHE_TTL_MS && parsed.data) {
        return parsed.data;
      }
    }
  } catch {
    /* ignore corrupt cache */
  }
  const { data } = await api.get("/masters/", { skipAuth: true });
  try {
    localStorage.setItem(MASTER_CACHE_KEY, JSON.stringify({ ts: Date.now(), data }));
  } catch {
    /* ignore quota */
  }
  return data;
}
