/**
 * DPDP Act 2023 Cookie Consent Banner with local persistence + server consent ledger sync.
 */
import { api } from "../core/api.js";
import { el } from "../core/utils.js";

const STORAGE_KEY = "ralt_cookie_consent_v1";

function getAnonId() {
  let id = localStorage.getItem("ralt_anon_id");
  if (!id) {
    id = (crypto?.randomUUID ? crypto.randomUUID() : `anon-${Date.now()}`);
    localStorage.setItem("ralt_anon_id", id);
  }
  return id;
}

export function mountCookieBanner() {
  if (localStorage.getItem(STORAGE_KEY)) return;
  if (document.getElementById("ralt-cookie-banner")) return;

  const saveChoice = async (granted, prefs) => {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({ granted, prefs, ts: Date.now() }));
    banner.remove();
    try {
      await api.post("/privacy/consents/", {
        consent_type: "cookies",
        granted,
        policy_version: "2026-01",
        preferences: prefs,
        anonymous_id: getAnonId(),
      });
    } catch { /* non-blocking if offline */ }
  };

  const banner = el(
    "div",
    {
      id: "ralt-cookie-banner",
      role: "dialog",
      "aria-label": "Cookie and privacy preferences",
      style: "position:fixed;bottom:16px;left:16px;right:16px;max-width:680px;margin:0 auto;z-index:90;background:var(--hh-surface,#fff);border:1px solid var(--hh-border,#cbd5e1);border-radius:14px;padding:16px 18px;box-shadow:0 16px 40px rgba(15,23,42,0.16);display:flex;justify-content:space-between;align-items:center;gap:14px;flex-wrap:wrap;",
    },
    [
      el("div", { class: "text-xs", style: "color:var(--hh-text,#334155);line-height:1.5;max-width:440px;" }, [
        "We use essential cookies for sign-in security and optional analytics cookies to improve job search (DPDP Act 2023). Read our ",
        el("a", { href: "/user/privacy-policy.html", style: "color:#2563eb;font-weight:600;", text: "Privacy Policy" }),
        ".",
      ]),
      el("div", { class: "flex gap-2" }, [
        el("button", {
          type: "button",
          class: "hh-btn hh-btn-sm hh-btn-outline",
          text: "Essential Only",
          onClick: () => saveChoice(false, { essential: true, analytics: false }),
        }),
        el("button", {
          type: "button",
          class: "hh-btn hh-btn-sm hh-btn-primary",
          text: "Accept All",
          onClick: () => saveChoice(true, { essential: true, analytics: true }),
        }),
      ]),
    ]
  );

  document.body.appendChild(banner);
}
