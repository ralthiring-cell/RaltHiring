/**
 * Route guards redirecting unauthenticated or unauthorized visitors cleanly.
 */
import { bootstrapAuth } from "./auth.js";

export async function requireAuth(loginPath = "/user/login.html") {
  const user = await bootstrapAuth();
  if (!user) {
    const next = encodeURIComponent(window.location.pathname + window.location.search);
    window.location.replace(`${loginPath}?next=${next}`);
    return null;
  }
  return user;
}

export async function requireRole(allowedRoles, loginPath = "/user/login.html", fallbackPath = "/user/jobs.html") {
  const user = await requireAuth(loginPath);
  if (!user) return null;
  if (!allowedRoles.includes(user.role)) {
    window.location.replace(fallbackPath);
    return null;
  }
  return user;
}

export async function redirectIfAuthenticated(defaultPath = "/user/jobs.html") {
  const user = await bootstrapAuth();
  if (user) {
    const isAdminRole = ["recruiter", "moderator", "super_admin"].includes(user.role);
    window.location.replace(isAdminRole ? "/admin/dashboard.html" : defaultPath);
    return true;
  }
  return false;
}
