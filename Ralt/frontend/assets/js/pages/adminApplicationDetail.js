import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { API_ORIGIN } from "../core/config.js";
import { el, formatDate, getQueryParams } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

const STATUSES = ["applied", "viewed", "shortlisted", "interview", "offered", "rejected"];
let appId = null;

function formatDT(iso) {
  try { return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }); } catch { return iso; }
}

async function downloadIcs(interviewId) {
  try {
    const blob = await api.downloadBlob(`/admin/interviews/${interviewId}/ics/`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ralt-interview-${interviewId}.ics`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("Downloaded .ics invite.");
  } catch (err) { toast.error(err.message); }
}

async function load() {
  const { data: a } = await api.get(`/admin/applications/${appId}/`);
  const statusSel = el("select", { class: "hh-select" }, STATUSES.map((s) => el("option", { value: s, selected: a.status === s, text: s })));
  const statusNote = el("input", { class: "hh-input", placeholder: "Optional note emailed to candidate" });
  const privateNote = el("textarea", { class: "hh-textarea", rows: "2", placeholder: "Internal note (hidden from candidate)" });

  // Interview scheduler form defaults to tomorrow + 1 hour
  const defaultDt = new Date(Date.now() + 24 * 60 * 60 * 1000);
  defaultDt.setMinutes(0, 0, 0);
  const localIso = new Date(defaultDt.getTime() - defaultDt.getTimezoneOffset() * 60000).toISOString().slice(0, 16);

  const intvTitle = el("input", { class: "hh-input", placeholder: "e.g., Technical Round 1", value: "Technical Round 1" });
  const intvType = el("select", { class: "hh-select" }, [
    el("option", { value: "video", text: "Video Call" }),
    el("option", { value: "phone", text: "Phone Screen" }),
    el("option", { value: "onsite", text: "On-site" }),
  ]);
  const intvAt = el("input", { class: "hh-input", type: "datetime-local", value: localIso });
  const intvDur = el("input", { class: "hh-input", type: "number", min: "15", max: "240", value: "45" });
  const intvLink = el("input", { class: "hh-input", placeholder: "https://meet.google.com/..." });
  const intvAddr = el("input", { class: "hh-input", placeholder: "Office address (for on-site)" });
  const intvPanel = el("input", { class: "hh-input", placeholder: "Interviewer name(s)" });
  const intvNotes = el("input", { class: "hh-input", placeholder: "Candidate prep notes" });

  const matchCard = a.match
    ? el("div", { class: "mt-4", style: "padding:14px 16px;border:1px solid var(--hh-border);border-radius:12px;background:var(--hh-surface-subtle);" }, [
        el("div", { class: "flex items-center gap-2 flex-wrap mb-2" }, [
          el("strong", { class: "text-sm", text: "Smart Match Breakdown" }),
          el("span", { class: `hh-match-pill hh-match-${a.match.tier || "good"}`, text: `✦ ${a.match.score}% Match` }),
        ]),
        (a.match.reasons || []).length ? el("div", { class: "text-xs text-muted mb-2", text: a.match.reasons.join(" · ") }) : null,
        el("div", { class: "flex gap-1 flex-wrap" }, [
          ...(a.match.matched_skills || []).map((s) => el("span", { class: "hh-chip hh-chip-success", text: `✓ ${s}` })),
          ...(a.match.missing_skills || []).map((m) => el("span", { class: "hh-chip hh-chip-warning", text: `Missing: ${m.name}` })),
        ]),
      ])
    : null;

  const badgesRow = (a.candidate.verified_badges || []).length
    ? el("div", { class: "flex gap-2 flex-wrap mt-2" }, a.candidate.verified_badges.map((b) =>
        el("span", { class: "hh-badge-verified", text: `✓ Verified ${b.skill_name} (${b.best_score_pct}%)` })
      ))
    : null;

  document.getElementById("app-detail-host").replaceChildren(
    el("div", { class: "hh-card mb-4", style: "padding:24px;" }, [
      el("div", { class: "flex justify-between flex-wrap gap-3 items-start" }, [
        el("div", {}, [
          el("h1", { style: "font-size:1.5rem;", text: a.candidate.full_name }),
          el("div", { class: "text-sm text-muted mt-1", text: `${a.candidate.email} · ${a.candidate.phone || "No phone"}` }),
          el("div", { class: "text-sm mt-2", text: `Applied for: ${a.job.title} (${a.job.company_name})` }),
          badgesRow,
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
      matchCard,
      a.cover_letter ? el("p", { class: "text-sm mt-4", text: `Cover Letter: ${String(a.cover_letter).replace(/<[^>]*>/g, "")}` }) : null,
      (a.screening_answers || []).length
        ? el("div", { class: "mt-4" }, [
            el("h3", { class: "text-sm mb-2", text: "Screening Answers" }),
            ...a.screening_answers.map((sa) => el("div", { class: "text-sm mb-1", text: `• ${sa.question_text}: ${sa.answer_text}` })),
          ])
        : null,
    ]),

    el("div", { class: "hh-card mb-4", style: "padding:20px;" }, [
      el("h3", { class: "mb-3", text: "Schedule Interview" }),
      el("div", { class: "hh-kpi-grid", style: "grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px;" }, [
        el("div", {}, [el("label", { class: "hh-label", text: "Round Title" }), intvTitle]),
        el("div", {}, [el("label", { class: "hh-label", text: "Type" }), intvType]),
        el("div", {}, [el("label", { class: "hh-label", text: "Date & Time" }), intvAt]),
        el("div", {}, [el("label", { class: "hh-label", text: "Duration (mins)" }), intvDur]),
        el("div", {}, [el("label", { class: "hh-label", text: "Meeting Link (video)" }), intvLink]),
        el("div", {}, [el("label", { class: "hh-label", text: "Address (on-site)" }), intvAddr]),
        el("div", {}, [el("label", { class: "hh-label", text: "Interviewer(s)" }), intvPanel]),
        el("div", {}, [el("label", { class: "hh-label", text: "Notes" }), intvNotes]),
      ]),
      el("div", { class: "mt-3" }, [
        el("button", {
          type: "button",
          class: "hh-btn hh-btn-primary",
          text: "Schedule & Notify Candidate",
          onClick: async () => {
            if (!intvAt.value) { toast.warning("Select a date and time."); return; }
            try {
              await api.post(`/admin/applications/${appId}/interviews/`, {
                round_title: intvTitle.value.trim(),
                interview_type: intvType.value,
                scheduled_at: new Date(intvAt.value).toISOString(),
                duration_minutes: Number(intvDur.value || 45),
                meeting_link: intvLink.value.trim(),
                location_address: intvAddr.value.trim(),
                interviewer_names: intvPanel.value.trim(),
                notes: intvNotes.value.trim(),
              });
              toast.success("Interview scheduled & candidate notified!");
              load();
            } catch (err) { toast.error(err.message); }
          },
        }),
      ]),
      (a.interviews || []).length
        ? el("div", { class: "flex flex-col gap-3 mt-4" }, a.interviews.map((iv) =>
            el("div", { class: `hh-interview-card ${iv.status === "cancelled" ? "is-cancelled" : iv.status === "completed" ? "is-completed" : ""}` }, [
              el("div", { class: "flex justify-between flex-wrap gap-2 items-start" }, [
                el("div", {}, [
                  el("strong", { text: iv.round_title }),
                  el("div", { class: "text-xs text-muted mt-1", text: `${iv.interview_type_label} · ${formatDT(iv.scheduled_at)} (${iv.duration_minutes} mins)` }),
                  iv.interviewer_names ? el("div", { class: "text-xs text-muted", text: `Panel: ${iv.interviewer_names}` }) : null,
                ]),
                el("div", { class: "flex gap-2" }, [
                  el("span", { class: "hh-chip hh-chip-primary", text: iv.status_label }),
                  el("span", { class: "hh-chip", text: `RSVP: ${iv.candidate_response_label}` }),
                ]),
              ]),
              el("div", { class: "flex gap-2 flex-wrap" }, [
                el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-outline", text: "Download .ics", onClick: () => downloadIcs(iv.id) }),
                iv.status !== "completed" && iv.status !== "cancelled"
                  ? el("button", {
                      type: "button", class: "hh-btn hh-btn-sm hh-btn-soft", text: "Mark Completed",
                      onClick: async () => { await api.patch(`/admin/interviews/${iv.id}/`, { status: "completed" }); toast.success("Marked completed."); load(); },
                    })
                  : null,
                iv.status !== "cancelled" && iv.status !== "completed"
                  ? el("button", {
                      type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Cancel",
                      onClick: async () => { await api.patch(`/admin/interviews/${iv.id}/`, { status: "cancelled" }); toast.info("Interview cancelled."); load(); },
                    })
                  : null,
              ]),
            ])
          ))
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
