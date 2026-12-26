import { confirmDialog } from "../components/modal.js";
import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { requireRole } from "../core/guards.js";
import { el, formatDate } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

async function downloadExport(id) {
  try {
    const blob = await api.downloadBlob(`/privacy/exports/${id}/download/`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ralt-my-data-${id}.zip`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("Data export ZIP downloaded.");
  } catch (err) { toast.error(err.message); }
}

async function load() {
  const host = document.getElementById("privacy-center-host");
  const [prefRes, expRes, delRes] = await Promise.all([
    api.get("/notifications/preferences/"),
    api.get("/privacy/exports/"),
    api.get("/privacy/deletion/"),
  ]);
  const pref = prefRes.data || {};
  const exports = expRes.data || [];
  const del = delRes.data || { pending: false };

  const mkToggle = (label, field, checked) => {
    const cb = el("input", { type: "checkbox", checked: Boolean(checked), style: "width:18px;height:18px;accent-color:#2563eb;" });
    cb.addEventListener("change", async () => {
      try {
        await api.patch("/notifications/preferences/", { [field]: cb.checked });
        toast.success("Preference saved.");
      } catch (err) { toast.error(err.message); cb.checked = !cb.checked; }
    });
    return el("label", { class: "flex items-center justify-between gap-3 text-sm", style: "cursor:pointer;padding:8px 0;" }, [
      el("span", { text: label }), cb,
    ]);
  };

  host.replaceChildren(
    el("section", { class: "nh-card" }, [
      el("h2", { style: "font-size:1.15rem;", text: "Email & Communication Preferences" }),
      pref.suppressed ? el("div", { class: "hh-chip hh-chip-danger mt-2", text: `Suppressed (${pref.suppression_reason})` }) : null,
      el("div", { class: "mt-3" }, [
        mkToggle("Job alert digests", "job_alerts_enabled", pref.job_alerts_enabled),
        mkToggle("Application status & interview updates", "application_updates_enabled", pref.application_updates_enabled),
        mkToggle("Career tips & platform updates", "marketing_enabled", pref.marketing_enabled),
      ]),
    ]),
    el("section", { class: "nh-card" }, [
      el("div", { class: "flex justify-between items-center flex-wrap gap-3" }, [
        el("div", {}, [
          el("h2", { style: "font-size:1.15rem;", text: "Download My Data (Portability)" }),
          el("p", { class: "text-xs text-muted mt-1", text: "Export your account, profile, applications, verified badges, and consent logs as JSON inside a ZIP." }),
        ]),
        el("button", {
          type: "button", class: "nh-blue-pill", text: "Request Data Export",
          onClick: async () => {
            await api.post("/privacy/exports/", {});
            toast.success("Data export prepared!");
            load();
          },
        }),
      ]),
      exports.length
        ? el("div", { class: "flex flex-col gap-2 mt-4" }, exports.map((ex) =>
            el("div", { class: "flex justify-between items-center flex-wrap gap-2 text-sm", style: "padding:10px 12px;border:1px solid var(--hh-border);border-radius:10px;" }, [
              el("span", { text: `Export #${ex.id} · ${ex.status} · ${formatDate(ex.created_at)}` }),
              ex.status === "ready"
                ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-outline", text: "Download ZIP", onClick: () => downloadExport(ex.id) })
                : null,
            ])
          ))
        : null,
    ]),
    el("section", { class: "nh-card", style: "border-color:#fecaca;" }, [
      el("h2", { style: "font-size:1.15rem;color:#b91c1c;", text: "Delete My Account" }),
      del.pending
        ? el("div", { class: "mt-3" }, [
            el("p", { class: "text-sm", text: `Your account is scheduled for anonymization on ${formatDate(del.scheduled_for)}.` }),
            el("button", {
              type: "button", class: "hh-btn hh-btn-outline mt-3", text: "Cancel Deletion Request",
              onClick: async () => { await api.delete("/privacy/deletion/"); toast.success("Deletion request cancelled."); load(); },
            }),
          ])
        : el("div", { class: "mt-2" }, [
            el("p", { class: "text-xs text-muted mb-3", text: "Starts a 14-day grace period. After that, personal data is irreversibly anonymized and all active sessions are revoked while legal audit minimums remain." }),
            el("button", {
              type: "button", class: "hh-btn hh-btn-danger", text: "Request Account Deletion",
              onClick: async () => {
                if (await confirmDialog({ title: "Delete Account", message: "Schedule your account for deletion after the 14-day grace period?", confirmLabel: "Request Deletion", danger: true })) {
                  await api.post("/privacy/deletion/", { reason: "Self-service DPDP request." });
                  toast.info("Deletion scheduled with a 14-day grace period.");
                  load();
                }
              },
            }),
          ]),
    ])
  );
}

(async () => {
  await initUserPage();
  if (!(await requireRole(["job_seeker", "recruiter", "moderator", "super_admin"]))) return;
  load();
})();
