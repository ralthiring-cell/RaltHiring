/**
 * Shared layout bootstrap: applies theme, mounts Naukri-style navbar,
 * and builds the rich multi-column RALT Hiring footer.
 */
import { mountCookieBanner } from "../components/cookieConsent.js";
import { mountNavbar } from "../components/navbar.js";
import { initTelemetry } from "../core/telemetry.js";
import { el, initTheme } from "../core/utils.js";

export async function initUserPage() {
  initTelemetry();
  initTheme();
  const navHost = document.getElementById("hh-navbar");
  if (navHost) await mountNavbar(navHost);

  const footerHost = document.getElementById("hh-footer");
  if (footerHost) {
    const col = (links) =>
      el(
        "div",
        { class: "flex flex-col gap-2 text-sm" },
        links.map(([label, href]) => el("a", { href, text: label, style: "color:var(--nh-sub);" }))
      );

    footerHost.replaceChildren(
      el("footer", { style: "background:var(--hh-surface);border-top:1px solid var(--nh-card-border);margin-top:48px;padding:40px 0 24px;" }, [
        el("div", { class: "container" }, [
          el("div", { style: "display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:28px;align-items:start;" }, [
            el("div", {}, [
              el("a", { class: "nh-logo", href: "/user/index.html" }, [
                el("span", { class: "nh-logo-circle", text: "R" }),
                el("span", { text: "RALT Hiring" }),
              ]),
              el("div", { class: "text-xs fw-600 mt-4", style: "color:var(--nh-sub);", text: "Connect with us" }),
              el("div", { class: "flex gap-2 mt-2 text-sm text-muted" }, ["in", "𝕏", "f", "◎"].map((s) => el("span", { class: "hh-icon-btn", style: "width:30px;height:30px;font-size:0.75rem;", text: s }))),
            ]),
            col([["About us", "/user/index.html"], ["Browse Jobs", "/user/jobs.html"], ["Employer home", "/admin/login.html"], ["Companies", "/user/companies.html"]]),
            col([["Career Advice", "/user/career-advice.html"], ["Job Alerts", "/user/alerts.html"], ["Saved Jobs", "/user/saved-jobs.html"], ["My Applications", "/user/my-applications.html"]]),
            col([["Privacy policy", "/user/privacy-policy.html"], ["Terms & conditions", "/user/terms.html"], ["Privacy Center (DPDP)", "/user/privacy-center.html"], ["Assessments", "/user/assessments.html"]]),
            el("div", { class: "nh-card", style: "padding:16px;border-radius:14px;" }, [
              el("div", { class: "fw-700 text-sm", text: "Apply on the go" }),
              el("div", { class: "text-xs text-muted mt-1", text: "Real-time job updates anywhere." }),
              el("div", { class: "flex gap-2 mt-3 flex-wrap" }, [
                el("span", { class: "hh-chip", style: "background:#0f172a;color:#fff;border:0;padding:6px 12px;", text: "▶ Google Play" }),
                el("span", { class: "hh-chip", style: "background:#0f172a;color:#fff;border:0;padding:6px 12px;", text: " App Store" }),
              ]),
            ]),
          ]),
          el("div", { class: "text-xs text-muted mt-6", style: "padding-top:16px;border-top:1px solid var(--nh-card-border);display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;" }, [
            el("span", { text: "© 2026 RALT Hiring. All rights reserved." }),
            el("span", { text: "Built with Django 5, MySQL 8 & Vanilla ES Modules." }),
          ]),
        ]),
      ])
    );
  }
  mountCookieBanner();
}
