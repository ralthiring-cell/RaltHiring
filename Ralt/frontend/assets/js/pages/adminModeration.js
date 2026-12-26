import { toast } from "../components/toast.js";
import { createEmptyState } from "../components/ui.js";
import { api } from "../core/api.js";
import { clearChildren, el, formatDate } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

const selectedJobIds = new Set();

async function bulkDecide(decision) {
  if (!selectedJobIds.size) { toast.warning("Select at least one job first."); return; }
  try {
    const { data } = await api.post("/admin/moderation/jobs/bulk/", {
      job_ids: [...selectedJobIds],
      decision,
      reason_template: decision === "approved" ? "approved_clean" : "policy_violation",
    });
    selectedJobIds.clear();
    toast.success(`Updated ${data.updated} job(s) to ${decision}.`);
    load();
  } catch (err) { toast.error(err.message); }
}

async function decideOne(jobId, decision, reasonTemplate, note) {
  try {
    await api.post(`/admin/moderation/jobs/${jobId}/decide/`, {
      decision,
      reason_template: reasonTemplate,
      notes: note,
    });
    toast.success(`Job marked ${decision.replace("_", " ")}.`);
    load();
  } catch (err) { toast.error(err.message); }
}

async function load() {
  const decision = document.getElementById("mod-decision-filter").value;
  const { data, meta } = await api.get(`/admin/moderation/jobs/?decision=${encodeURIComponent(decision)}`);
  const templates = meta?.reason_templates || {};
  const host = document.getElementById("mod-queue-host");
  clearChildren(host);
  if (!(data || []).length) {
    host.append(createEmptyState({ title: "Queue is clear", message: `No jobs in '${decision}' state.` }));
    return;
  }

  data.forEach((item) => {
    const cb = el("input", {
      type: "checkbox",
      checked: selectedJobIds.has(item.job_id),
      style: "width:16px;height:16px;accent-color:#2563eb;",
      onChange: () => { if (cb.checked) selectedJobIds.add(item.job_id); else selectedJobIds.delete(item.job_id); },
    });
    const reasonSel = el("select", { class: "hh-select", style: "width:auto;" }, [
      el("option", { value: "", text: "Reason template..." }),
      ...Object.entries(templates).map(([k, v]) => el("option", { value: k, text: v })),
    ]);
    const noteIn = el("input", { class: "hh-input", placeholder: "Custom note (optional)", style: "max-width:260px;" });
    const diffEntries = Object.entries(item.diff_json || {});

    host.append(
      el("div", { class: "hh-card", style: "padding:18px;" }, [
        el("div", { class: "flex justify-between flex-wrap gap-3 items-start" }, [
          el("div", { class: "flex gap-3 items-start" }, [
            item.decision === "pending" ? cb : null,
            el("div", {}, [
              el("strong", { text: item.job_title }),
              el("div", { class: "text-xs text-muted mt-1", text: `${item.company_name} (${item.verification_level}) · Submitted by ${item.submitted_by} · SLA due ${formatDate(item.sla_due_at)}` }),
            ]),
          ]),
          el("div", { class: "flex gap-2 flex-wrap" }, [
            el("span", { class: `hh-chip ${item.risk_level === "high" ? "hh-chip-danger" : item.risk_level === "medium" ? "hh-chip-warning" : "hh-chip-success"}`, text: `Risk ${item.risk_score}/100 (${item.risk_level})` }),
            item.sla_breached ? el("span", { class: "hh-chip hh-chip-danger", text: "SLA Breached" }) : null,
            el("span", { class: "hh-chip", text: item.decision }),
          ]),
        ]),
        (item.risk_reasons || []).length
          ? el("div", { class: "text-xs mt-2", style: "color:#b45309;", text: `Flags: ${item.risk_reasons.join(" · ")}` })
          : null,
        diffEntries.length
          ? el("div", { class: "mt-3 flex flex-col gap-2", style: "padding:10px;background:var(--hh-surface-subtle);border-radius:8px;" }, [
              el("strong", { class: "text-xs", text: "Edit Diff (Before → After)" }),
              ...diffEntries.map(([field, vals]) =>
                el("div", { class: "text-xs", style: "display:grid;grid-template-columns:1fr 1fr;gap:8px;" }, [
                  el("div", { style: "color:#b91c1c;", text: `[${field} before] ${vals.before}` }),
                  el("div", { style: "color:#15803d;", text: `[${field} after] ${vals.after}` }),
                ])
              ),
            ])
          : null,
        item.decision === "pending"
          ? el("div", { class: "flex gap-2 flex-wrap items-center mt-3" }, [
              reasonSel, noteIn,
              el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-primary", text: "Approve", onClick: () => decideOne(item.job_id, "approved", reasonSel.value || "approved_clean", noteIn.value.trim()) }),
              el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-soft", text: "Needs Changes", onClick: () => decideOne(item.job_id, "needs_changes", reasonSel.value || "missing_jd", noteIn.value.trim()) }),
              el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Reject", onClick: () => decideOne(item.job_id, "rejected", reasonSel.value || "scam_risk", noteIn.value.trim()) }),
            ])
          : null,
      ])
    );
  });
}

(async () => {
  if (!(await initAdminPage(["moderator", "super_admin"]))) return;
  document.getElementById("mod-decision-filter").addEventListener("change", load);
  document.getElementById("btn-bulk-approve").addEventListener("click", () => bulkDecide("approved"));
  document.getElementById("btn-bulk-reject").addEventListener("click", () => bulkDecide("rejected"));
  load();
})();
