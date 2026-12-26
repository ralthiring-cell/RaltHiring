/**
 * RALT Hiring Top Navbar — crisp Lucide-style SVG icons, Jobs dropdown,
 * centered pill search, notification bell, and right slide-over Profile Drawer.
 */
import { api } from "../core/api.js";
import { bootstrapAuth, logout } from "../core/auth.js";
import { setState, subscribe } from "../core/store.js";
import { clearChildren, el, initials, toggleTheme } from "../core/utils.js";
import { icon } from "./icons.js";
import { toast } from "./toast.js";

export function createCompletionRing(pct = 0, name = "U", size = 56, fontSize = "1rem") {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0));
  const color = clamped >= 80 ? "#22a06b" : clamped >= 50 ? "#f59e0b" : "#2563eb";
  return el(
    "div",
    {
      class: "nh-ring",
      style: `width:${size}px;height:${size}px;background:conic-gradient(${color} ${clamped * 3.6}deg, #e2e8f0 0deg);`,
    },
    [
      el("div", { class: "nh-ring-inner" }, [
        el("div", { class: "nh-ring-avatar", style: `font-size:${fontSize};`, text: initials(name) }),
      ]),
      el("span", { class: "nh-ring-pct", text: `${clamped}%` }),
    ]
  );
}

async function openProfileDrawer(user, unreadCount) {
  let pct = 75;
  let headline = user.role === "job_seeker" ? "Job Seeker on RALT Hiring" : user.role.replace("_", " ");
  let appCount = 0;
  let savedCount = 0;

  if (user.role === "job_seeker") {
    try {
      const [pRes, aRes, sRes] = await Promise.all([
        api.get("/profiles/me/"),
        api.get("/applications/?page_size=1"),
        api.get("/jobs/saved/?page_size=1"),
      ]);
      pct = pRes.data?.profile_completion_pct ?? 0;
      headline = pRes.data?.headline || headline;
      appCount = aRes.meta?.total ?? 0;
      savedCount = sRes.meta?.total ?? 0;
    } catch { /* fallbacks */ }
  }

  const close = () => {
    document.removeEventListener("keydown", onEsc);
    backdrop.remove();
    drawer.remove();
  };
  const onEsc = (e) => { if (e.key === "Escape") close(); };
  const backdrop = el("div", { class: "nh-drawer-backdrop", onClick: close });

  const menuLink = (iconName, label, href, onClick = null) => {
    const content = [icon(iconName, 17, "var(--nh-sub)"), el("span", { text: label })];
    return onClick
      ? el("button", { type: "button", class: "nh-side-link", style: "border:0;background:transparent;cursor:pointer;width:100%;text-align:left;", onClick }, content)
      : el("a", { class: "nh-side-link", href }, content);
  };

  const drawer = el("aside", { class: "nh-drawer", role: "dialog", "aria-label": "Account menu" }, [
    el("div", { class: "flex justify-end" }, [
      el("button", { type: "button", class: "hh-icon-btn", "aria-label": "Close drawer", onClick: close }, icon("x", 18)),
    ]),
    el("div", { class: "flex gap-4 items-center" }, [
      createCompletionRing(pct, user.full_name, 70, "1.2rem"),
      el("div", { style: "min-width:0;" }, [
        el("div", { class: "fw-700", style: "font-size:1.08rem;color:var(--nh-ink);", text: user.full_name }),
        el("div", { class: "text-xs text-muted mt-1", text: headline }),
        el("a", {
          href: user.role === "job_seeker" ? "/user/profile.html" : "/admin/dashboard.html",
          class: "text-sm fw-600",
          style: "display:inline-block;margin-top:6px;color:var(--nh-blue);",
          text: user.role === "job_seeker" ? "View & Update Profile" : "Open Admin Panel",
        }),
      ]),
    ]),
    user.role === "job_seeker"
      ? el("div", { class: "nh-perf-box" }, [
          el("div", { class: "flex justify-between items-center" }, [
            el("strong", { class: "text-sm", text: "Your profile performance" }),
            el("span", { class: "text-xs text-muted", text: "Live" }),
          ]),
          el("div", { class: "nh-perf-grid", style: "text-align:center;" }, [
            el("a", { href: "/user/my-applications.html", style: "border-right:1px solid var(--nh-card-border);padding-right:8px;" }, [
              el("div", { class: "nh-perf-num", style: "font-size:1.35rem;color:var(--nh-ink);", text: String(appCount) }),
              el("div", { class: "text-xs text-muted", text: "Applications" }),
              el("span", { class: "text-xs fw-600", style: "color:var(--nh-blue);", text: "View all" }),
            ]),
            el("a", { href: "/user/saved-jobs.html" }, [
              el("div", { class: "nh-perf-num", style: "font-size:1.35rem;color:var(--nh-ink);", text: String(savedCount) }),
              el("div", { class: "text-xs text-muted", text: "Saved Jobs" }),
              el("span", { class: "text-xs fw-600", style: "color:var(--nh-blue);", text: "View all" }),
            ]),
          ]),
        ])
      : null,
    el("nav", { class: "flex flex-col gap-1", style: "border-top:1px solid var(--nh-card-border);padding-top:12px;" }, [
      menuLink("home", "My Home", "/user/index.html"),
      menuLink("briefcase", "Recommended Jobs", "/user/jobs.html"),
      user.role === "job_seeker" ? menuLink("clipboard", "Application Status", "/user/my-applications.html") : null,
      user.role === "job_seeker" ? menuLink("bookmark", "Saved Jobs", "/user/saved-jobs.html") : null,
      user.role === "job_seeker" ? menuLink("award", "Skill Assessments", "/user/assessments.html") : null,
      user.role === "job_seeker" ? menuLink("clock", "Job Alerts", "/user/alerts.html") : null,
      menuLink("bell", `Notifications${unreadCount ? ` (${unreadCount})` : ""}`, "/user/notifications.html"),
      menuLink("book", "Career Advice", "/user/career-advice.html"),
      ["recruiter", "moderator", "super_admin"].includes(user.role)
        ? menuLink("layoutDashboard", "Admin Panel", "/admin/dashboard.html")
        : null,
      menuLink("moon", "Toggle Dark Mode", "#", () => toggleTheme()),
      menuLink("logout", "Logout", "#", async () => {
        await logout();
        close();
        toast.info("Signed out.");
        window.location.href = "/user/login.html";
      }),
    ]),
  ]);

  document.addEventListener("keydown", onEsc);
  document.body.append(backdrop, drawer);
}

export async function mountNavbar(container, { activePath = window.location.pathname } = {}) {
  if (!container) return;
  await bootstrapAuth();

  const header = el("header", { class: "nh-header" });
  const navRight = el("div", { class: "flex items-center gap-3" });
  const jobsDrop = el("div", { class: "nh-dropdown-panel hidden", role: "menu" }, [
    el("a", { class: "nh-dropdown-row", href: "/user/jobs.html" }, [el("span", { text: "Recommended jobs" })]),
    el("a", { class: "nh-dropdown-row", href: "/user/my-applications.html" }, [
      el("span", { text: "Application status" }),
      el("span", { class: "nh-pill-new", text: "Track" }),
    ]),
    el("a", { class: "nh-dropdown-row", href: "/user/saved-jobs.html" }, [el("span", { text: "Saved jobs" })]),
    el("a", { class: "nh-dropdown-row", href: "/user/alerts.html" }, [
      el("span", { text: "Job alerts" }),
      el("span", { class: "nh-pill-new", text: "Live" }),
    ]),
  ]);

  const jobsBtn = el("button", {
    type: "button",
    class: `nh-nav-link ${activePath.endsWith("/jobs.html") ? "active" : ""}`,
    "aria-expanded": "false",
    onClick: (e) => {
      e.stopPropagation();
      const open = jobsDrop.classList.contains("hidden");
      jobsDrop.classList.toggle("hidden", !open);
      jobsBtn.setAttribute("aria-expanded", String(open));
    },
  }, [el("span", { text: "Jobs" })]);

  const searchInput = el("input", { type: "search", placeholder: "Search jobs here", "aria-label": "Search jobs" });
  const searchForm = el("form", {
    class: "nh-nav-search",
    role: "search",
    onSubmit: (e) => {
      e.preventDefault();
      const q = searchInput.value.trim();
      window.location.href = `/user/jobs.html${q ? `?q=${encodeURIComponent(q)}` : ""}`;
    },
  }, [searchInput, el("button", { type: "submit", "aria-label": "Search" }, icon("search", 15, "#ffffff", 2.2))]);

  const renderRight = ({ user, unreadCount }) => {
    clearChildren(navRight);
    if (!user) {
      navRight.append(
        el("button", { type: "button", class: "hh-icon-btn", "aria-label": "Toggle theme", onClick: () => toggleTheme() }, icon("moon", 17)),
        el("a", { class: "nh-outline-pill", style: "padding:7px 16px;font-size:0.85rem;", href: "/user/login.html", text: "Login" }),
        el("a", { class: "nh-blue-pill", style: "padding:8px 18px;font-size:0.85rem;", href: "/user/register.html", text: "Register" })
      );
      return;
    }

    navRight.append(
      el("a", { class: "hh-icon-btn", href: "/user/notifications.html", "aria-label": "Notifications" }, [
        icon("bell", 18),
        unreadCount > 0 ? el("span", { class: "hh-badge-count", text: unreadCount > 9 ? "9+" : String(unreadCount) }) : null,
      ]),
      el("button", {
        type: "button",
        class: "nh-avatar-pill",
        "aria-label": "Open profile drawer",
        onClick: () => openProfileDrawer(user, unreadCount),
      }, [
        icon("menu", 16, "var(--nh-sub)"),
        el("span", { class: "nh-mini-avatar", text: initials(user.full_name) }),
        unreadCount > 0 ? el("span", { class: "nh-pill-badge", text: unreadCount > 9 ? "9+" : String(unreadCount) }) : null,
      ])
    );
  };

  document.addEventListener("click", () => {
    jobsDrop.classList.add("hidden");
    jobsBtn.setAttribute("aria-expanded", "false");
  });

  header.append(
    el("div", { class: "container nh-nav-inner" }, [
      el("div", { class: "flex items-center gap-6" }, [
        el("a", { class: "nh-logo", href: "/user/index.html" }, [
          el("span", { class: "nh-logo-circle", text: "R" }),
          el("span", {}, ["RALT ", el("span", { style: "color:var(--hh-navy);", text: "Hiring" })]),
        ]),
        el("nav", { class: "nh-nav-links", "aria-label": "Primary navigation" }, [
          el("div", { class: "nh-nav-item" }, [jobsBtn, jobsDrop]),
          el("a", { class: `nh-nav-link ${activePath.endsWith("/companies.html") ? "active" : ""}`, href: "/user/companies.html", text: "Companies" }),
          el("a", { class: `nh-nav-link ${activePath.endsWith("/assessments.html") ? "active" : ""}`, href: "/user/assessments.html", text: "Assessments" }),
          el("a", { class: `nh-nav-link ${activePath.endsWith("/career-advice.html") ? "active" : ""}`, href: "/user/career-advice.html", text: "Career Advice" }),
        ]),
      ]),
      el("div", { class: "flex items-center gap-3" }, [searchForm, navRight]),
    ])
  );

  clearChildren(container);
  container.append(header);
  subscribe(renderRight);

  const user = await bootstrapAuth();
  if (user) {
    try {
      const { data } = await api.get("/notifications/unread-count/");
      setState({ unreadCount: data.unread_count || 0 });
    } catch { /* silent */ }
  }
}
