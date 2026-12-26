/**
 * Shared Admin / Recruiter sidebar layout with RBAC guard & role-aware menu.
 */
import { logout } from "../core/auth.js";
import { requireRole } from "../core/guards.js";
import { el, initTheme, toggleTheme } from "../core/utils.js";
import { toast } from "../components/toast.js";

const NAV_ITEMS = [
  { href: "/admin/dashboard.html", label: "Dashboard", icon: "📊", roles: ["recruiter", "moderator", "super_admin"] },
  { href: "/admin/jobs.html", label: "Jobs", icon: "💼", roles: ["recruiter", "moderator", "super_admin"] },
  { href: "/admin/job-form.html", label: "Post a Job", icon: "➕", roles: ["recruiter", "moderator", "super_admin"] },
  { href: "/admin/applications.html", label: "Applications", icon: "🗂", roles: ["recruiter", "moderator", "super_admin"] },
  { href: "/admin/interviews.html", label: "Interviews", icon: "📅", roles: ["recruiter", "moderator", "super_admin"] },
  { href: "/admin/company-kyc.html", label: "Company KYC", icon: "🪪", roles: ["recruiter", "moderator", "super_admin"] },
  { href: "/admin/moderation-queue.html", label: "Moderation Queue", icon: "⚖", roles: ["moderator", "super_admin"] },
  { href: "/admin/reports-queue.html", label: "Reports & Appeals", icon: "🚩", roles: ["moderator", "super_admin"] },
  { href: "/admin/companies.html", label: "Companies & Reviews", icon: "🏢", roles: ["recruiter", "moderator", "super_admin"] },
  { href: "/admin/reports.html", label: "Reports", icon: "📈", roles: ["recruiter", "moderator", "super_admin"] },
  { href: "/admin/users.html", label: "Users", icon: "👥", roles: ["moderator", "super_admin"] },
  { href: "/admin/masters.html", label: "Master Data", icon: "🏷", roles: ["moderator", "super_admin"] },
  { href: "/admin/articles.html", label: "Career Articles", icon: "📝", roles: ["moderator", "super_admin"] },
  { href: "/admin/audit-logs.html", label: "Audit Logs", icon: "🛡", roles: ["moderator", "super_admin"] },
  { href: "/admin/settings.html", label: "Site Settings", icon: "⚙", roles: ["super_admin"] },
];

export async function initAdminPage(allowedRoles = ["recruiter", "moderator", "super_admin"]) {
  initTheme();
  const user = await requireRole(allowedRoles, "/admin/login.html", "/admin/dashboard.html");
  if (!user) return null;

  const sidebarHost = document.getElementById("admin-sidebar");
  if (sidebarHost) {
    const active = window.location.pathname;
    sidebarHost.className = "hh-admin-sidebar";
    sidebarHost.replaceChildren(
      el("a", { class: "hh-brand mb-4", href: "/admin/dashboard.html", style: "padding:4px 8px;" }, [
        el("span", { class: "hh-brand-mark", text: "R" }),
        el("span", {}, ["RALT ", el("span", { class: "accent", text: "Hiring" })]),
      ]),
      el("div", { class: "text-xs text-muted", style: "padding:0 12px 8px;" }, `${user.full_name} · ${user.role}`),
      ...NAV_ITEMS.filter((i) => i.roles.includes(user.role)).map((item) =>
        el("a", {
          class: `hh-admin-nav-link ${active.endsWith(item.href) ? "active" : ""}`,
          href: item.href,
          text: `${item.icon} ${item.label}`,
        })
      ),
      el("div", { style: "margin-top:auto;padding-top:16px;border-top:1px solid var(--hh-border);display:flex;flex-direction:column;gap:6px;" }, [
        el("a", { class: "hh-admin-nav-link", href: "/user/jobs.html", text: "🌐 View Public Portal" }),
        el("button", { type: "button", class: "hh-admin-nav-link", style: "border:0;background:transparent;cursor:pointer;", text: "◐ Toggle Theme", onClick: () => toggleTheme() }),
        el("button", {
          type: "button",
          class: "hh-admin-nav-link",
          style: "border:0;background:transparent;cursor:pointer;color:var(--hh-danger);",
          text: "🚪 Logout",
          onClick: async () => {
            await logout();
            toast.info("Signed out.");
            window.location.href = "/admin/login.html";
          },
        }),
      ])
    );
  }
  return user;
}
