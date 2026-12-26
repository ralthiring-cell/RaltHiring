import { toast } from "../components/toast.js";
import { createEmptyState } from "../components/ui.js";
import { api } from "../core/api.js";
import { clearChildren, el } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

function formatDT(iso) {
  try { return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }); } catch { return iso; }
}

async function downloadIcs(id) {
  try {
    const blob = await api.downloadBlob(`/admin/interviews/${id}/ics/`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ralt-interview-${id}.ics`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("Downloaded .ics invite.");
  } catch (err) { toast.error(err.message); }
}

async function load() {
  const filterVal = document.getElementById("intv-filter").value;
  const query = filterVal === "upcoming" ? "?upcoming=1" : filterVal ? `?status=${filterVal}` : "";
  const { data } = await api.get(`/admin/interviews/${query}`);
  const host = document.getElementById("admin-interviews-host");
  clearChildren(host);
  if (!(data || []).length) {
    host.append(createEmptyState({ title: "No interviews found", message: "Open any application in the Applications board to schedule an interview slot.", actionLabel: "Open Applications", onAction: () => { window.location.href = "/admin/applications.html"; } }));
    return;
  }
  data.forEach((iv) => {
    host.append(
      el("div", { class: `hh-interview-card ${iv.status === "cancelled" ? "is-cancelled" : iv.status === "completed" ? "is-completed" : ""}` }, [
        el("div", { class: "flex justify-between flex-wrap gap-2 items-start" }, [
          el("div", {}, [
            el("a", { class: "fw-700", href: `/admin/application-detail.html?id=${iv.application_id}`, text: `${iv.candidate_name} — ${iv.round_title}` }),
            el("div", { class: "text-sm text-muted mt-1", text: `${iv.job_title} (${iv.company_name}) · ${iv.interview_type_label} · ${formatDT(iv.scheduled_at)} (${iv.duration_minutes} mins)` }),
            iv.interviewer_names ? el("div", { class: "text-xs text-muted", text: `Panel: ${iv.interviewer_names}` }) : null,
          ]),
          el("div", { class: "flex gap-2 flex-wrap" }, [
            el("span", { class: "hh-chip hh-chip-primary", text: iv.status_label }),
            el("span", { class: `hh-chip ${iv.candidate_response === "accepted" ? "hh-chip-success" : iv.candidate_response === "declined" ? "hh-chip-danger" : ""}`, text: `RSVP: ${iv.candidate_response_label}` }),
          ]),
        ]),
        el("div", { class: "flex gap-2 flex-wrap" }, [
          iv.meeting_link ? el("a", { href: iv.meeting_link, target: "_blank", rel: "noopener noreferrer", class: "hh-btn hh-btn-sm hh-btn-primary", text: "Join Link" }) : null,
          el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-outline", text: "Download .ics", onClick: () => downloadIcs(iv.id) }),
          iv.status !== "completed" && iv.status !== "cancelled"
            ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-soft", text: "Complete", onClick: async () => { await api.patch(`/admin/interviews/${iv.id}/`, { status: "completed" }); toast.success("Marked completed."); load(); } })
            : null,
          iv.status !== "cancelled" && iv.status !== "completed"
            ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Cancel", onClick: async () => { await api.patch(`/admin/interviews/${iv.id}/`, { status: "cancelled" }); toast.info("Cancelled."); load(); } })
            : null,
        ]),
      ])
    );
  });
}

(async () => {
  if (!(await initAdminPage())) return;
  document.getElementById("intv-filter").addEventListener("change", load);
  load();
})();
