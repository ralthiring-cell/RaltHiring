import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { API_ORIGIN } from "../core/config.js";
import { el, formatDate, getQueryParams } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

const STATUSES = ["applied", "viewed", "shortlisted", "interview", "offered", "rejected"];
let appId = null;

async function load() {
  const { data: a } = await api.get(`/admin/applications/${appId}/`);
  const statusSel = el("select", { class: "hh-select" }, STATUSES.map((s) => el("option", { value: s, selected: a.status === s, text: s })));
  const statusNote = el("input", { class: "hh-input", placeholder: "Optional note emailed to candidate" });
  const privateNote = el("textarea", { class: "hh-textarea", rows: "2", placeholder: "Internal note (hidden from candidate)" });

  document.getElementById("app-detail-host").replaceChildren(
    el("div", { class: "hh-card mb-4", style: "padding:24px;" }, [
      el("div", { class: "flex justify-between flex-wrap gap-3 items-start" }, [
        el("div", {}, [
          el("h1", { style: "font-size:1.5rem;", text: a.candidate.full_name }),
          el("div", { class: "text-sm text-muted mt-1", text: `${a.candidate.email} · ${a.candidate.phone || "No phone"}` }),
          el("div", { class: "text-sm mt-2", text: `Applied for: ${a.job.title} (${a.job.company_name})` }),
        ]),
        el("div", { class: "flex gap-2 items-center" }, [
          el("span", { class: "hh-chip hh-chip-primary", text: a.status_label }),
          el("a", {
            class: "hh-btn hh-btn-sm hh-btn-outline",
            href: `${API_ORIGIN}${a.resume_download.download_url}`,
            target: "_blank",
            rel: "noopener",
            text: "Download Resume",
          }),
        ]),
      ]),
      a.cover_letter ? el("p", { class: "text-sm mt-4", text: `Cover Letter: ${String(a.cover_letter).replace(/<[^>]*>/g, "")}` }) : null,
      (a.screening_answers || []).length
        ? el("div", { class: "mt-4" }, [
            el("h3", { class: "text-sm mb-2", text: "Screening Answers" }),
            ...a.screening_answers.map((sa) => el("div", { class: "text-sm mb-1", text: `• ${sa.question_text}: ${sa.answer_text}` })),
          ])
        : null,
    ]),

    el("div", { class: "hh-card mb-4", style: "padding:20px;" }, [
      el("h3", { class: "mb-3", text: "Update Status" }),
      el("div", { class: "flex gap-2 flex-wrap" }, [
        statusSel, statusNote,
        el("button", {
          type: "button", class: "hh-btn hh-btn-primary", text: "Update",
          onClick: async () => {
            try {
              await api.post(`/admin/applications/${appId}/status/`, { status: statusSel.value, note: statusNote.value.trim() });
              toast.success("Status updated and candidate notified!");
              load();
            } catch (err) { toast.error(err.message); }
          },
        }),
      ]),
    ]),

    el("div", { class: "hh-card mb-4", style: "padding:20px;" }, [
      el("h3", { class: "mb-3", text: "Internal Recruiter Notes" }),
      el("div", { class: "flex gap-2 mb-3" }, [
        privateNote,
        el("button", {
          type: "button", class: "hh-btn hh-btn-soft", text: "Add Note",
          onClick: async () => {
            if (!privateNote.value.trim()) return;
            await api.post(`/admin/applications/${appId}/notes/`, { body: privateNote.value.trim() });
            toast.success("Note saved.");
            load();
          },
        }),
      ]),
      ...(a.recruiter_notes || []).map((n) =>
        el("div", { class: "text-sm mb-2", style: "padding:10px;background:var(--hh-surface-subtle);border-radius:8px;" }, [
          el("div", { text: n.body }),
          el("div", { class: "text-xs text-muted mt-1", text: `${n.author_name} · ${formatDate(n.created_at)}` }),
        ])
      ),
    ]),

    el("div", { class: "hh-card", style: "padding:20px;" }, [
      el("h3", { class: "mb-3", text: "Status History" }),
      ...(a.status_history || []).map((h) =>
        el("div", { class: "text-sm mb-2", style: "border-left:3px solid var(--hh-primary);padding-left:10px;" }, [
          el("strong", { text: `${h.from_status ? `${h.from_status} → ` : ""}${h.to_status}` }),
          el("div", { class: "text-xs text-muted", text: `${h.changed_by_name} · ${formatDate(h.created_at)}${h.note ? ` · ${h.note}` : ""}` }),
        ])
      ),
    ])
  );
}

(async () => {
  if (!(await initAdminPage())) return;
  appId = getQueryParams().id;
  if (appId) load();
})();
