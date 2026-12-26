import { toast } from "../components/toast.js";
import { createEmptyState } from "../components/ui.js";
import { api } from "../core/api.js";
import { clearChildren, el, formatDate } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

async function load() {
  const st = document.getElementById("rep-status-filter").value;
  const { data } = await api.get(`/admin/reports/${st ? `?status=${st}` : ""}`);
  const host = document.getElementById("reports-queue-host");
  clearChildren(host);
  if (!(data || []).length) {
    host.append(createEmptyState({ title: "No reports", message: "No reports match the selected status." }));
    return;
  }
  data.forEach((r) => {
    const noteIn = el("input", { class: "hh-input", placeholder: "Resolution note...", style: "max-width:260px;" });
    host.append(
      el("div", { class: "hh-card", style: "padding:18px;" }, [
        el("div", { class: "flex justify-between flex-wrap gap-2 items-start" }, [
          el("div", {}, [
            el("strong", { text: `${r.target_type.toUpperCase()} #${r.target_id} — ${r.reason_label}` }),
            el("div", { class: "text-xs text-muted mt-1", text: `Filed ${formatDate(r.created_at)}${r.auto_hidden_triggered ? " · Auto-hidden threshold reached" : ""}` }),
            r.details ? el("p", { class: "text-sm mt-2", text: r.details }) : null,
          ]),
          el("span", { class: `hh-chip ${r.status === "open" ? "hh-chip-danger" : r.status === "resolved" ? "hh-chip-success" : ""}`, text: r.status }),
        ]),
        r.status === "open" || r.status === "under_review"
          ? el("div", { class: "flex gap-2 flex-wrap mt-3" }, [
              noteIn,
              r.target_type === "job"
                ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Hide Job & Resolve", onClick: async () => { await api.post(`/admin/reports/${r.id}/handle/`, { status: "resolved", action_taken: "hide_job", resolution_note: noteIn.value.trim() }); toast.success("Job hidden."); load(); } })
                : null,
              r.target_type === "company"
                ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Suspend Company", onClick: async () => { await api.post(`/admin/reports/${r.id}/handle/`, { status: "resolved", action_taken: "suspend_company", resolution_note: noteIn.value.trim() }); toast.success("Company suspended."); load(); } })
                : null,
              r.target_type === "user"
                ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-soft", text: "Warn User", onClick: async () => { await api.post(`/admin/reports/${r.id}/handle/`, { status: "resolved", action_taken: "warn_user", resolution_note: noteIn.value.trim() }); toast.success("Warning sent."); load(); } })
                : null,
              el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-outline", text: "Dismiss", onClick: async () => { await api.post(`/admin/reports/${r.id}/handle/`, { status: "dismissed", action_taken: "", resolution_note: noteIn.value.trim() }); toast.info("Report dismissed."); load(); } }),
            ])
          : null,
        (r.appeals || []).length
          ? el("div", { class: "mt-3 flex flex-col gap-2", style: "padding:10px;background:var(--hh-surface-subtle);border-radius:8px;" }, r.appeals.map((ap) =>
              el("div", { class: "flex justify-between flex-wrap gap-2 items-center text-xs" }, [
                el("span", { text: `Appeal #${ap.id} (${ap.status}): ${ap.message}` }),
                ap.status === "pending"
                  ? el("div", { class: "flex gap-1" }, [
                      el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-outline", text: "Uphold", onClick: async () => { await api.post(`/admin/appeals/${ap.id}/review/`, { status: "upheld" }); load(); } }),
                      el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-primary", text: "Overturn", onClick: async () => { await api.post(`/admin/appeals/${ap.id}/review/`, { status: "overturned" }); load(); } }),
                    ])
                  : null,
              ])
            ))
          : null,
      ])
    );
  });
}

(async () => {
  if (!(await initAdminPage(["moderator", "super_admin"]))) return;
  document.getElementById("rep-status-filter").addEventListener("change", load);
  load();
})();
