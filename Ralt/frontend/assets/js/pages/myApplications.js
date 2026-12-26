import { confirmDialog, openModal } from "../components/modal.js";
import { toast } from "../components/toast.js";
import { createEmptyState, createTabs } from "../components/ui.js";
import { api } from "../core/api.js";
import { requireRole } from "../core/guards.js";
import { clearChildren, el, formatDate } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

const STATUS_BADGE = {
  applied: "hh-chip-primary", viewed: "hh-chip", shortlisted: "hh-chip-purple",
  interview: "hh-chip-warning", offered: "hh-chip-success", rejected: "hh-chip-danger", withdrawn: "hh-chip",
};
const INTV_BADGE = {
  scheduled: "hh-chip-primary", rescheduled: "hh-chip-warning",
  completed: "hh-chip-success", cancelled: "hh-chip-danger", no_show: "hh-chip",
};
let activeStatus = "";

function formatDateTime(iso) {
  try {
    return new Date(iso).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" });
  } catch { return iso; }
}

async function downloadIcs(interviewId) {
  try {
    const blob = await api.downloadBlob(`/applications/interviews/${interviewId}/ics/`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `ralt-interview-${interviewId}.ics`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success("Calendar invite (.ics) downloaded!");
  } catch (err) { toast.error(err.message); }
}

async function loadInterviews() {
  const sec = document.getElementById("interviews-section");
  const list = document.getElementById("interviews-list");
  if (!sec || !list) return;
  try {
    const { data } = await api.get("/applications/interviews/");
    const items = data || [];
    sec.classList.toggle("hidden", !items.length);
    clearChildren(list);
    items.forEach((iv) => {
      const canRsvp = ["scheduled", "rescheduled"].includes(iv.status);
      list.append(
        el("div", { class: `hh-interview-card ${iv.status === "cancelled" ? "is-cancelled" : iv.status === "completed" ? "is-completed" : ""}` }, [
          el("div", { class: "flex justify-between flex-wrap gap-2 items-start" }, [
            el("div", {}, [
              el("strong", { text: `${iv.round_title} — ${iv.job_title}` }),
              el("div", { class: "text-sm text-muted mt-1", text: `${iv.company_name} · ${iv.interview_type_label} · ${formatDateTime(iv.scheduled_at)} (${iv.duration_minutes} mins)` }),
              iv.interviewer_names ? el("div", { class: "text-xs text-muted mt-1", text: `Interviewer(s): ${iv.interviewer_names}` }) : null,
              iv.notes ? el("div", { class: "text-xs mt-1", text: `Note: ${iv.notes}` }) : null,
            ]),
            el("div", { class: "flex gap-2 flex-wrap" }, [
              el("span", { class: `hh-chip ${INTV_BADGE[iv.status] || ""}`, text: iv.status_label }),
              el("span", { class: `hh-chip ${iv.candidate_response === "accepted" ? "hh-chip-success" : iv.candidate_response === "declined" ? "hh-chip-danger" : ""}`, text: `RSVP: ${iv.candidate_response_label}` }),
            ]),
          ]),
          el("div", { class: "flex gap-2 flex-wrap items-center mt-1" }, [
            iv.meeting_link && canRsvp
              ? el("a", { href: iv.meeting_link, target: "_blank", rel: "noopener noreferrer", class: "hh-btn hh-btn-sm hh-btn-primary", text: "Join Meeting" })
              : null,
            iv.location_address
              ? el("span", { class: "text-xs text-muted", text: `📍 ${iv.location_address}` })
              : null,
            el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-outline", text: "Download .ics Invite", onClick: () => downloadIcs(iv.id) }),
            canRsvp && iv.candidate_response !== "accepted"
              ? el("button", {
                  type: "button",
                  class: "hh-btn hh-btn-sm hh-btn-soft",
                  text: "Accept",
                  onClick: async () => {
                    await api.post(`/applications/interviews/${iv.id}/respond/`, { response: "accepted" });
                    toast.success("Interview accepted! Recruiter notified.");
                    loadInterviews();
                  },
                })
              : null,
            canRsvp && iv.candidate_response !== "declined"
              ? el("button", {
                  type: "button",
                  class: "hh-btn hh-btn-sm hh-btn-danger",
                  text: "Decline",
                  onClick: async () => {
                    if (await confirmDialog({ title: "Decline Interview", message: `Decline "${iv.round_title}" with ${iv.company_name}?`, confirmLabel: "Decline", danger: true })) {
                      await api.post(`/applications/interviews/${iv.id}/respond/`, { response: "declined", note: "Declined by candidate." });
                      toast.info("Interview declined and recruiter notified.");
                      loadInterviews();
                    }
                  },
                })
              : null,
          ]),
        ])
      );
    });
  } catch { /* silent */ }
}

async function viewTimeline(id) {
  const { data } = await api.get(`/applications/${id}/`);
  openModal({
    title: `${data.job.title} — Status Timeline`,
    body: el("div", { class: "flex flex-col gap-3" }, (data.status_history || []).map((h) =>
      el("div", { style: "border-left:3px solid var(--hh-primary);padding-left:12px;" }, [
        el("strong", { class: "text-sm", text: `${h.from_status ? `${h.from_status} → ` : ""}${h.to_status}` }),
        el("div", { class: "text-xs text-muted", text: `${h.changed_by_name} · ${formatDate(h.created_at)}` }),
        h.note ? el("div", { class: "text-sm mt-1", text: h.note }) : null,
      ])
    )),
  });
}

async function load() {
  const host = document.getElementById("apps-list");
  const { data } = await api.get(`/applications/${activeStatus ? `?status=${activeStatus}` : ""}`);
  clearChildren(host);
  if (!data.length) {
    host.append(createEmptyState({ title: "No applications yet", message: "Start applying to live jobs on RALT Hiring.", actionLabel: "Browse Jobs", onAction: () => { window.location.href = "/user/jobs.html"; } }));
    return;
  }
  data.forEach((a) => {
    const canWithdraw = !["rejected", "withdrawn"].includes(a.status);
    host.append(
      el("div", { class: "hh-card", style: "padding:18px;" }, [
        el("div", { class: "flex justify-between flex-wrap gap-3 items-start" }, [
          el("div", {}, [
            el("a", { class: "fw-700", href: `/user/job-detail.html?slug=${encodeURIComponent(a.job.slug)}`, text: a.job.title }),
            el("div", { class: "text-sm text-muted mt-1", text: `${a.job.company_name} · ${a.job.location} · Applied ${formatDate(a.created_at)}` }),
          ]),
          el("span", { class: `hh-chip ${STATUS_BADGE[a.status] || ""}`, text: a.status_label }),
        ]),
        el("div", { class: "flex gap-2 mt-3" }, [
          el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-outline", text: "Timeline", onClick: () => viewTimeline(a.id) }),
          canWithdraw
            ? el("button", {
                type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Withdraw",
                onClick: async () => {
                  if (await confirmDialog({ title: "Withdraw Application", message: `Withdraw from ${a.job.title}?`, confirmLabel: "Withdraw", danger: true })) {
                    await api.post(`/applications/${a.id}/withdraw/`, { reason: "Withdrawn by candidate." });
                    toast.info("Application withdrawn.");
                    load();
                  }
                },
              })
            : null,
        ]),
      ])
    );
  });
}

async function init() {
  await initUserPage();
  if (!(await requireRole(["job_seeker"]))) return;
  const tabHost = document.getElementById("app-tabs");
  const renderTabs = () => {
    tabHost.replaceChildren(
      createTabs({
        activeKey: activeStatus,
        items: [
          { key: "", label: "All" }, { key: "applied", label: "Applied" },
          { key: "shortlisted", label: "Shortlisted" }, { key: "interview", label: "Interview" },
          { key: "offered", label: "Offered" }, { key: "rejected", label: "Rejected" },
        ],
        onSelect: (k) => { activeStatus = k; renderTabs(); load(); },
      })
    );
  };
  renderTabs();
  await Promise.all([loadInterviews(), load()]);
}

init();
