/**
 * Reusable RaltHiring-style JobCard DOM component.
 * Uses el() strictly — zero innerHTML with untrusted data.
 */
import { el, getAvatarColor, initials, timeAgo } from "../core/utils.js";

export function createJobCard(job, { onToggleSave, onApply } = {}) {
  const companyName = job.company?.name || "Company";
  const logoNode = el(
    "div",
    {
      class: "hh-company-logo",
      style: job.company?.logo_url ? "" : `background:${getAvatarColor(companyName)};`,
    },
    job.company?.logo_url
      ? el("img", { src: job.company.logo_url, alt: `${companyName} logo`, loading: "lazy" })
      : initials(companyName)
  );

  const tags = [];
  if (job.match && typeof job.match.score === "number") {
    tags.push(
      el("span", {
        class: `hh-match-pill hh-match-${job.match.tier || "good"}`,
        title: (job.match.reasons || []).join(" · "),
        text: `✦ ${job.match.score}% Match`,
      })
    );
  }
  if (job.is_featured) tags.push(el("span", { class: "hh-chip hh-chip-primary", text: "Top Hiring" }));
  if (job.is_urgent) tags.push(el("span", { class: "hh-chip hh-chip-danger", text: "Urgent" }));
  if (job.work_mode === "remote") tags.push(el("span", { class: "hh-chip hh-chip-success", text: "Remote" }));

  const saveBtn = el("button", {
    type: "button",
    class: `hh-btn hh-btn-sm ${job.is_saved ? "hh-btn-soft" : "hh-btn-outline"}`,
    "aria-pressed": String(Boolean(job.is_saved)),
    text: job.is_saved ? "Saved" : "Save",
    onClick: () => {
      if (typeof onToggleSave === "function") onToggleSave(job, saveBtn);
    },
  });

  const applyBtn = el("button", {
    type: "button",
    class: `hh-btn hh-btn-sm ${job.has_applied ? "hh-btn-outline" : "hh-btn-primary"}`,
    disabled: Boolean(job.has_applied),
    text: job.has_applied ? "Applied ✓" : "Apply",
    onClick: () => {
      if (!job.has_applied && typeof onApply === "function") onApply(job, applyBtn);
    },
  });

  const skillChips = (job.skills || []).slice(0, 4).map((s) => el("span", { class: "hh-chip", text: s }));

  return el("article", { class: "hh-job-card", dataset: { jobSlug: job.slug } }, [
    el("div", { class: "hh-job-top" }, [
      el("div", { class: "flex gap-3", style: "min-width:0;" }, [
        logoNode,
        el("div", { style: "min-width:0;" }, [
          el("a", {
            class: "hh-job-title",
            href: `/user/job-detail.html?slug=${encodeURIComponent(job.slug)}`,
            text: job.title,
          }),
          el("div", { class: "flex items-center gap-2 flex-wrap mt-1 text-sm text-muted" }, [
            el("a", {
              href: `/user/company-detail.html?slug=${encodeURIComponent(job.company?.slug || "")}`,
              text: companyName,
              style: "color:var(--hh-text);font-weight:600;",
            }),
            job.company?.is_verified
              ? el("span", { class: "hh-chip hh-chip-success", text: "✓ Verified" })
              : null,
          ]),
        ]),
      ]),
      el("div", { class: "flex gap-1 flex-wrap" }, tags),
    ]),
    el("div", { class: "hh-job-meta" }, [
      el("span", { text: `📍 ${job.location?.city || "India"}` }),
      el("span", { text: `💼 ${job.experience_min}–${job.experience_max} yrs` }),
      el("span", { text: `💰 ${job.salary_display || "Not Disclosed"}` }),
      el("span", { text: `🏢 ${job.work_mode_label || job.work_mode}` }),
      el("span", { text: `⏱ ${job.job_type_label || job.job_type}` }),
    ]),
    skillChips.length ? el("div", { class: "flex gap-2 flex-wrap" }, skillChips) : null,
    el("div", { class: "hh-job-footer" }, [
      el("span", { class: "text-xs text-muted", text: `Posted ${timeAgo(job.published_at)}` }),
      el("div", { class: "flex gap-2" }, [saveBtn, applyBtn]),
    ]),
  ]);
}
