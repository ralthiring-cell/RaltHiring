/**
 * RALT Hiring Home Page:
 * - Hero Banner with single-row pill search, Kaushan Script badge, arched photo & floating chips
 * - 9-Column Category Strip with crisp Lucide-style SVG icons & color-tinted badges
 * - Balanced 3-Column Personalized Dashboard below (Profile Ring | Recommended & Featured | Safety & Advice)
 */
import { openApplyModal } from "../components/applyModal.js";
import { icon } from "../components/icons.js";
import { createCompletionRing } from "../components/navbar.js";
import { api } from "../core/api.js";
import { getCurrentUser } from "../core/auth.js";
import { clearChildren, el, getAvatarColor, initials, timeAgo } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

const HERO_CATEGORIES = [
  { icon: "code", color: "#2563eb", bg: "#eff6ff", name: "IT & Software", query: "industry=it-software" },
  { icon: "briefcase", color: "#d97706", bg: "#fffbeb", name: "Marketing", query: "department=marketing" },
  { icon: "barChart", color: "#059669", bg: "#ecfdf5", name: "Sales", query: "department=sales-growth" },
  { icon: "megaphone", color: "#7c3aed", bg: "#f5f3ff", name: "Design", query: "department=design-ux" },
  { icon: "wallet", color: "#0284c7", bg: "#f0f9ff", name: "Finance", query: "department=finance-accounting" },
  { icon: "heartPulse", color: "#e11d48", bg: "#fff1f2", name: "Healthcare", query: "industry=healthcare-healthtech" },
  { icon: "graduation", color: "#4f46e5", bg: "#eef2ff", name: "Education", query: "industry=edtech-learning" },
  { icon: "settings", color: "#334155", bg: "#f1f5f9", name: "Engineering", query: "department=software-engineering" },
];

function buildSwooshSvg() {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 320 18");
  svg.setAttribute("preserveAspectRatio", "none");
  svg.setAttribute("class", "rh-swoosh");
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", "M4 13 Q 160 2 316 11");
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", "#f6a723");
  path.setAttribute("stroke-width", "5.5");
  path.setAttribute("stroke-linecap", "round");
  svg.appendChild(path);
  return svg;
}

function renderHeroBanner({ totalJobs = 40, facets = null, popular = [] }) {
  const host = document.getElementById("hero-banner");
  if (!host) return;

  const qIn = el("input", { type: "search", placeholder: "Job title, skills or keyword", "aria-label": "Keyword" });
  const locIn = el("input", { type: "text", placeholder: "Location...", "aria-label": "Location" });
  const expSel = el("select", { "aria-label": "Experience" }, [
    el("option", { value: "", text: "Experience" }),
    el("option", { value: "0", text: "Fresher (0 yrs)" }),
    el("option", { value: "2", text: "1–3 Years" }),
    el("option", { value: "5", text: "3–6 Years" }),
    el("option", { value: "8", text: "6–10 Years" }),
    el("option", { value: "12", text: "10+ Years" }),
  ]);

  const form = el("form", {
    class: "rh-hero-search",
    role: "search",
    onSubmit: (e) => {
      e.preventDefault();
      const params = new URLSearchParams();
      if (qIn.value.trim()) params.set("q", qIn.value.trim());
      if (locIn.value.trim()) params.set("location", locIn.value.trim().toLowerCase());
      if (expSel.value !== "") params.set("experience", expSel.value);
      window.location.href = `/user/jobs.html${params.toString() ? `?${params}` : ""}`;
    },
  }, [
    el("div", { class: "rh-hs-field" }, [icon("search", 17, "var(--nh-muted)"), qIn]),
    el("div", { class: "rh-hs-field" }, [icon("mapPin", 17, "var(--nh-muted)"), locIn]),
    el("div", { class: "rh-hs-field" }, [icon("briefcase", 17, "var(--nh-muted)"), expSel]),
    el("button", { type: "submit", class: "rh-hs-btn" }, [icon("search", 16, "#ffffff", 2.2), el("span", { text: "Search Jobs" })]),
  ]);

  const popTags = (popular.length
    ? popular.map((p) => p.keyword)
    : ["Software Developer", "Data Scientist", "Frontend Developer", "Remote Jobs", "Full Stack Developer"]
  ).slice(0, 5);

  const indCounts = new Map((facets?.industries || []).map((i) => [i.slug, i.count]));
  const deptCounts = new Map((facets?.departments || []).map((d) => [d.slug, d.count]));

  const catItems = HERO_CATEGORIES.map((c) => {
    const [kind, slug] = c.query.split("=");
    const count = kind === "industry" ? indCounts.get(slug) : deptCounts.get(slug);
    return el("a", { class: "rh-cat-item", href: `/user/jobs.html?${c.query}` }, [
      el("span", { class: "rh-cat-badge", style: `background:${c.bg};` }, icon(c.icon, 22, c.color, 1.9)),
      el("span", { class: "rh-cat-nm", text: c.name }),
      el("span", { class: "rh-cat-ct", text: `${count ?? 0} open` }),
    ]);
  });
  catItems.push(
    el("a", { class: "rh-cat-item view-all", href: "/user/jobs.html" }, [
      el("span", { class: "rh-cat-badge", style: "background:rgba(37,99,235,0.12);" }, icon("grid", 21, "#2563eb", 1.9)),
      el("span", { class: "rh-cat-nm", text: "View All" }),
      el("span", { class: "rh-cat-ct", style: "color:var(--nh-blue);display:inline-flex;align-items:center;gap:3px;" }, ["Explore", icon("arrowRight", 12, "var(--nh-blue)", 2.2)]),
    ])
  );

  host.replaceChildren(
    el("div", { class: "rh-hero" }, [
      el("div", { class: "container" }, [
        el("div", { class: "rh-hero-grid" }, [
          el("div", {}, [
            el("h1", { class: "rh-hero-title" }, [
              "Find your next ",
              el("span", { class: "rh-blue" }, ["opportunity", buildSwooshSvg()]),
            ]),
            el("p", { class: "rh-hero-sub", text: "Discover thousands of verified jobs from top companies across India and take the next step in your career." }),
            form,
            el("div", { class: "flex gap-2 flex-wrap mt-4 items-center" }, [
              el("span", { class: "rh-icon-label text-sm fw-600", style: "color:var(--hh-navy);" }, [
                icon("flame", 16, "#f97316", 2),
                el("span", { text: "Popular Searches:" }),
              ]),
              ...popTags.map((tag) =>
                el("a", {
                  class: "hh-chip hh-chip-primary hh-chip-btn",
                  style: "border-radius:8px;padding:5px 12px;font-weight:500;",
                  href: `/user/jobs.html?q=${encodeURIComponent(tag)}`,
                  text: tag,
                })
              ),
            ]),
          ]),
          el("div", { class: "rh-hero-visual" }, [
            el("div", { class: "rh-blob-soft", "aria-hidden": "true" }),
            el("div", { class: "rh-blob-back", "aria-hidden": "true" }),
            el("div", { class: "rh-script" }, ["Build a", el("br"), "Better Career"]),
            el("div", { class: "rh-photo-arch" }, [
              el("img", { src: "/assets/img/hero_image.jpeg", alt: "Professionals building their career on RALT Hiring", loading: "eager" }),
            ]),
            el("div", { class: "rh-float-chip rh-float-top" }, [
              el("span", { class: "rh-cat-badge", style: "width:36px;height:36px;background:#dcfce7;border-radius:10px;" }, icon("checkCircle", 18, "#16a34a", 2)),
              el("div", {}, ["15+ Companies", el("small", { text: "Hiring actively" })]),
            ]),
            el("div", { class: "rh-float-chip rh-float-left" }, [
              el("span", { class: "rh-cat-badge", style: "width:36px;height:36px;background:#dbeafe;border-radius:10px;" }, icon("briefcase", 18, "#2563eb", 2)),
              el("div", {}, [`${totalJobs} Live Jobs`, el("small", { text: "Open right now" })]),
            ]),
          ]),
        ]),
        el("div", { class: "rh-cat-strip", "aria-label": "Job categories" }, catItems),
      ]),
    ])
  );
}

function miniJobCard(job) {
  return el("a", { class: "nh-mini-job-card", href: `/user/job-detail.html?slug=${encodeURIComponent(job.slug)}` }, [
    el("div", { class: "flex justify-between items-start" }, [
      el("div", { class: "nh-rec-logo", style: `width:42px;height:42px;background:${getAvatarColor(job.company.name)};`, text: initials(job.company.name) }),
      el("span", { class: "text-xs text-muted", text: timeAgo(job.published_at) }),
    ]),
    el("div", { class: "fw-700 text-sm", style: "color:var(--nh-ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;", text: job.title }),
    el("div", { class: "rh-icon-label text-xs text-muted" }, [
      el("span", { text: job.company.name }),
      icon("star", 12, "#f59e0b", 2.2),
      el("span", { text: job.company.avg_rating || "4.2" }),
    ]),
    el("div", { class: "rh-meta-line text-xs text-muted" }, [
      icon("mapPin", 13, "var(--nh-muted)"),
      el("span", { text: job.location.city }),
    ]),
  ]);
}

function wideRoleCard(job) {
  const btn = el("button", {
    type: "button",
    class: "hh-btn hh-btn-sm hh-btn-soft",
    style: "border-radius:999px;padding:7px 16px;",
    disabled: Boolean(job.has_applied),
    text: job.has_applied ? "Applied" : "Share interest",
    onClick: () => openApplyModal(job, { onApplied: () => { btn.disabled = true; btn.textContent = "Applied"; } }),
  });
  return el("article", { class: "nh-wide-job-card" }, [
    el("div", { class: "flex justify-between items-start gap-2" }, [
      el("div", { style: "min-width:0;" }, [
        el("a", { class: "fw-700", style: "color:var(--nh-ink);font-size:0.98rem;", href: `/user/job-detail.html?slug=${encodeURIComponent(job.slug)}`, text: job.title }),
        el("div", { class: "text-xs text-muted mt-1", text: job.company.name }),
      ]),
      el("span", { class: "text-xs text-muted", style: "white-space:nowrap;", text: timeAgo(job.published_at) }),
    ]),
    el("div", { class: "flex gap-2 flex-wrap" }, [
      el("span", { class: "hh-chip hh-chip-warning rh-icon-label" }, [icon("star", 11, "#d97706", 2.2), `${job.company.avg_rating || "4.1"}+`]),
      el("span", { class: "hh-chip", text: job.work_mode_label }),
      job.is_urgent ? el("span", { class: "hh-chip hh-chip-danger", text: "Urgent" }) : null,
    ]),
    el("div", { class: "nh-rec-meta", style: "gap:6px 14px;" }, [
      el("span", { class: "rh-meta-line" }, [icon("briefcase", 14, "var(--nh-muted)"), `${job.experience_min}–${job.experience_max} Yrs`]),
      el("span", { class: "rh-meta-line" }, [icon("rupee", 14, "var(--nh-muted)"), job.salary_display]),
      el("span", { class: "rh-meta-line" }, [icon("mapPin", 14, "var(--nh-muted)"), job.location.city]),
    ]),
    el("div", { class: "flex justify-between items-center mt-1", style: "padding-top:12px;border-top:1px solid var(--nh-card-border);" }, [
      el("div", { class: "flex items-center gap-2" }, [
        el("div", { class: "nh-rec-logo", style: `width:32px;height:32px;font-size:0.74rem;background:${getAvatarColor(job.company.name)};`, text: initials(job.company.name) }),
        el("span", { class: "text-xs text-muted fw-600", text: job.company.is_verified ? "Verified Employer" : "Hiring now" }),
      ]),
      btn,
    ]),
  ]);
}

async function init() {
  await initUserPage();
  const root = document.getElementById("home-root");
  const user = getCurrentUser();

  const [allJobsRes, featRes, artRes, facRes, popRes] = await Promise.all([
    api.get("/jobs/?page_size=12"),
    api.get("/jobs/?featured=true&page_size=6"),
    api.get("/articles/?page_size=2", { skipAuth: true }),
    api.get("/jobs/facets/", { skipAuth: true }),
    api.get("/jobs/popular-searches/", { skipAuth: true }),
  ]);

  renderHeroBanner({
    totalJobs: allJobsRes.meta?.total || 0,
    facets: facRes.data,
    popular: popRes.data || [],
  });

  let profile = { profile_completion_pct: 0, headline: "Complete your profile to stand out" };
  let appCount = 0;
  let savedCount = 0;
  if (user && user.role === "job_seeker") {
    try {
      const [pRes, aRes, sRes] = await Promise.all([
        api.get("/profiles/me/"),
        api.get("/applications/?page_size=1"),
        api.get("/jobs/saved/?page_size=1"),
      ]);
      profile = pRes.data;
      appCount = aRes.meta.total || 0;
      savedCount = sRes.meta.total || 0;
    } catch { /* fallback */ }
  }

  const navRow = (iconName, label, href, active = false) =>
    el("a", { class: `nh-side-link ${active ? "active" : ""}`, href }, [
      icon(iconName, 17, active ? "var(--nh-ink)" : "var(--nh-sub)"),
      el("span", { text: label }),
    ]);

  const leftCol = user
    ? el("aside", { class: "nh-sticky-col" }, [
        el("div", { class: "nh-card", style: "text-align:center;" }, [
          createCompletionRing(profile.profile_completion_pct || 0, user.full_name, 88, "1.6rem"),
          el("h2", { class: "mt-4", style: "font-size:1.12rem;letter-spacing:-0.015em;", text: user.full_name }),
          el("p", { class: "text-xs text-muted mt-1", text: profile.headline || user.role }),
          el("a", {
            href: user.role === "job_seeker" ? "/user/profile.html" : "/admin/dashboard.html",
            class: "nh-blue-pill mt-4",
            style: "width:100%;",
            text: user.role === "job_seeker" ? "View profile" : "Open Admin Panel",
          }),
          user.role === "job_seeker"
            ? el("div", { class: "nh-perf-box mt-4", style: "text-align:left;" }, [
                el("div", { class: "text-sm fw-700", text: "Profile performance" }),
                el("div", { class: "nh-perf-grid" }, [
                  el("a", { href: "/user/my-applications.html" }, [
                    el("div", { class: "text-xs text-muted", text: "Applied jobs" }),
                    el("div", { class: "nh-perf-num rh-icon-label" }, [String(appCount), icon("chevronRight", 14, "var(--nh-blue)", 2.2)]),
                  ]),
                  el("a", { href: "/user/saved-jobs.html" }, [
                    el("div", { class: "text-xs text-muted", text: "Saved jobs" }),
                    el("div", { class: "nh-perf-num rh-icon-label" }, [String(savedCount), icon("chevronRight", 14, "var(--nh-blue)", 2.2)]),
                  ]),
                ]),
              ])
            : null,
          el("nav", { class: "nh-side-nav mt-4", style: "text-align:left;" }, [
            navRow("home", "My home", "/user/index.html", true),
            navRow("briefcase", "Jobs", "/user/jobs.html"),
            navRow("building", "Companies", "/user/companies.html"),
            navRow("book", "Career Advice", "/user/career-advice.html"),
          ]),
        ]),
      ])
    : el("aside", { class: "nh-sticky-col" }, [
        el("div", { class: "nh-card", style: "text-align:center;" }, [
          el("span", { class: "rh-cat-badge", style: "background:#eff6ff;margin:0 auto;" }, icon("briefcase", 22, "#2563eb")),
          el("h2", { class: "mt-3", style: "font-size:1.12rem;", text: "New to RALT Hiring?" }),
          el("p", { class: "text-sm text-muted mt-2", text: "Build your profile once and apply to verified companies in one click." }),
          el("a", { href: "/user/register.html", class: "nh-blue-pill mt-4", style: "width:100%;", text: "Create free account" }),
          el("a", { href: "/user/login.html", class: "nh-outline-pill mt-2", style: "width:100%;justify-content:center;", text: "Login" }),
        ]),
      ]);

  const latestArt = (artRes.data || [])[0];
  const rightCol = el("aside", { class: "nh-sticky-col" }, [
    el("div", { class: "nh-card", style: "text-align:center;" }, [
      el("div", { class: "nh-safety-icon", style: "margin:0 auto;" }, icon("shield", 24, "#ffffff", 2)),
      el("h3", { class: "mt-3", style: "font-size:1.02rem;", text: "Never pay anyone to get a job" }),
      el("p", { class: "text-xs text-muted mt-2", style: "line-height:1.65;", text: "Fraudsters may ask you to invest money for interviews. Genuine employers never charge candidates." }),
      el("a", { href: "/user/career-advice.html", class: "text-sm fw-600", style: "display:inline-block;margin-top:10px;color:var(--nh-blue);", text: "Learn more" }),
    ]),
    latestArt
      ? el("div", { class: "nh-card" }, [
          el("span", { class: "hh-chip hh-chip-primary", text: latestArt.category }),
          el("h3", { class: "mt-2", style: "font-size:0.98rem;line-height:1.4;", text: latestArt.title }),
          el("p", { class: "text-xs text-muted mt-2", style: "line-height:1.6;", text: latestArt.excerpt }),
          el("a", { href: "/user/career-advice.html", class: "rh-icon-label text-sm fw-600", style: "margin-top:12px;color:var(--nh-blue);" }, [
            "Read guide",
            icon("arrowRight", 14, "var(--nh-blue)", 2),
          ]),
        ])
      : null,
  ]);

  const recStrip = el("div", { class: "nh-scroll-row mt-3" });
  const tabsHost = el("div", { class: "nh-tabs-bar mt-2" });
  const tabDefs = [
    { key: "all", label: `All (${allJobsRes.meta.total || 0})`, url: "/jobs/?page_size=10" },
    { key: "featured", label: "Featured", url: "/jobs/?featured=true&page_size=10" },
    { key: "remote", label: "Remote", url: "/jobs/?work_mode=remote&page_size=10" },
    { key: "urgent", label: "Urgent", url: "/jobs/?urgent=true&page_size=10" },
  ];
  let activeTab = "all";

  const drawTabs = () => {
    clearChildren(tabsHost);
    tabDefs.forEach((t) => {
      tabsHost.append(
        el("button", {
          type: "button",
          class: `nh-tab-btn ${activeTab === t.key ? "active" : ""}`,
          text: t.label,
          onClick: async () => {
            activeTab = t.key;
            drawTabs();
            const { data } = await api.get(t.url);
            recStrip.replaceChildren(...(data || []).map(miniJobCard));
          },
        })
      );
    });
  };
  drawTabs();
  recStrip.replaceChildren(...(allJobsRes.data || []).slice(0, 8).map(miniJobCard));

  const centerCol = el("section", { class: "flex flex-col gap-5", style: "min-width:0;" }, [
    el("div", { class: "nh-promo-banner" }, [
      el("div", { class: "flex items-start gap-3" }, [
        el("span", { class: "rh-cat-badge", style: "background:#ffffff;box-shadow:0 4px 12px rgba(37,99,235,0.12);" }, icon("bell", 20, "#2563eb", 2)),
        el("div", {}, [
          el("span", { class: "hh-chip hh-chip-purple", text: "Smart Job Alerts" }),
          el("h2", { class: "mt-2", style: "font-size:1.18rem;", text: "Get instant matches for your target role & LPA" }),
          el("div", { class: "flex gap-2 flex-wrap mt-2" }, [
            el("span", { class: "hh-chip", text: "Daily Digest" }),
            el("span", { class: "hh-chip", text: "Instant Email" }),
            el("span", { class: "hh-chip", text: "Zero Spam" }),
          ]),
        ]),
      ]),
      el("a", { href: user ? "/user/alerts.html" : "/user/register.html", class: "nh-blue-pill", text: "Create alert" }),
    ]),

    el("div", { class: "nh-card" }, [
      el("div", { class: "flex justify-between items-center" }, [
        el("h2", { style: "font-size:1.14rem;", text: "Recommended jobs for you" }),
        el("a", { href: "/user/jobs.html", class: "rh-icon-label text-sm fw-600", style: "color:var(--nh-blue);" }, ["View all", icon("chevronRight", 15, "var(--nh-blue)", 2.2)]),
      ]),
      tabsHost,
      recStrip,
    ]),

    el("div", { class: "nh-card" }, [
      el("div", { class: "flex justify-between items-center mb-3" }, [
        el("div", {}, [
          el("h2", { class: "rh-icon-label", style: "font-size:1.14rem;" }, [
            icon("zap", 18, "#2563eb", 2.1),
            el("span", { text: `${featRes.meta.total || 0} Featured roles from top companies` }),
          ]),
          el("p", { class: "text-xs text-muted mt-1", text: "Verified employers actively reviewing applications this week" }),
        ]),
        el("a", { href: "/user/jobs.html?featured=true", class: "rh-icon-label text-sm fw-600", style: "color:var(--nh-blue);" }, ["View all", icon("chevronRight", 15, "var(--nh-blue)", 2.2)]),
      ]),
      el("div", { class: "nh-scroll-row" }, (featRes.data || []).map(wideRoleCard)),
    ]),
  ]);

  root.replaceChildren(el("div", { class: "nh-home-grid" }, [leftCol, centerCol, rightCol]));
}

init();
