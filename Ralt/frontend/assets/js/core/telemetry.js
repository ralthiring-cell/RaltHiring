/**
 * Frontend lightweight error & performance telemetry (Sentry-compatible hook).
 * Configure window.__RALT_SENTRY_DSN__ in deployment HTML/env to forward errors.
 */
const capturedErrors = [];

export function initTelemetry() {
  if (window.__RALT_TELEMETRY_INIT__) return;
  window.__RALT_TELEMETRY_INIT__ = true;

  window.addEventListener("error", (ev) => {
    reportClientError("window.error", ev.message, {
      file: ev.filename,
      line: ev.lineno,
      col: ev.colno,
    });
  });

  window.addEventListener("unhandledrejection", (ev) => {
    reportClientError("unhandledrejection", String(ev.reason?.message || ev.reason || "Promise rejected"));
  });
}

export function reportClientError(kind, message, extra = {}) {
  const entry = {
    kind,
    message: String(message || "").slice(0, 400),
    path: window.location.pathname,
    ts: new Date().toISOString(),
    ...extra,
  };
  capturedErrors.push(entry);
  if (capturedErrors.length > 50) capturedErrors.shift();

  // Optional Sentry SDK global hook (loaded externally only when DSN is configured)
  if (window.Sentry && typeof window.Sentry.captureMessage === "function") {
    window.Sentry.captureMessage(`[${kind}] ${entry.message}`, { extra: entry });
  }
}

export function getCapturedErrors() {
  return [...capturedErrors];
}
