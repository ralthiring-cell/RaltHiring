import { openApplyModal } from "../components/applyModal.js";
import { createJobCard } from "../components/jobCard.js";
import { openModal } from "../components/modal.js";
import { toast } from "../components/toast.js";
import { createErrorState } from "../components/ui.js";
import { api } from "../core/api.js";
import { isAuthenticated } from "../core/auth.js";
import { clearChildren, el, formatDate, getAvatarColor, getQueryParams, initials } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

function injectJobPostingSchema(job) {
  const existing = document.getElementById("hh-jobposting-ld");
  if (existing) existing.remove();
  const script = document.createElement("script");
  script.id = "hh-jobposting-ld";
  script.type = "application/ld+json";
  script.textContent = JSON.stringify({
    "@context": "https://schema.org/",
    "@type": "JobPosting",
    title: job.title,
    description: (job.description || "").replace(/<[^>]*>/g, ""),
    datePosted: job.published_at,
    validThrough: job.expires_at,
    employmentType: job.job_type.toUpperCase(),
    hiringOrganization: { "@type": "Organization", name: job.company?.name },
    jobLocation: {
      "@type": "Place",
      address: { "@type": "PostalAddress", addressLocality: job.location?.city, addressCountry: "IN" },
    },
  });
  document.head.append(script);
}

function renderMultiline(text) {
  // Strip any residual HTML tags defensively when displaying rich text via textContent
  const plain = String(text || "").replace(/<\/(p|li|br|h[1-6])>/gi, "\n").replace(/<[^>]*>/g, "");
  return el(
    "div",
    { class: "flex flex-col gap-2 text-sm", style: "line-height:1.7;white-space:pre-line;" },
    plain.trim() || "Not specified."
  );
}

function renderMatchCard(match) {
  if (!match || typeof match.score !== "number") return null;
  const barColor =
    match.tier === "excellent" ? "#16a34a" :
    match.tier === "good" ? "#2563eb" :
    match.tier === "partial" ? "#d97706" : "#64748b";
  const matched = match.matched_skills || [];
  const missing = match.missing_skills || [];

  return el("div", { class: "mt-4", style: "padding:16px 18px;border:1px solid var(--hh-border);border-radius:14px;background:var(--hh-surface-subtle);" }, [
    el("div", { class: "flex justify-between items-center flex-wrap gap-2 mb-2" }, [
      el("div", { class: "flex items-center gap-2" }, [
        el("strong", { text: "Smart Job Match Score" }),
        el("span", { class: `hh-match-pill hh-match-${match.tier || "good"}`, text: `✦ ${match.score}% Match` }),
      ]),
      missing.length
        ? el("a", {
            href: "/user/assessments.html",
            class: "text-xs fw-700",
            style: "color:#2563eb;",
            text: "Earn Verified Skill Badges →",
          })
        : el("span", { class: "text-xs fw-600", style: "color:#166534;", text: "All listed skills matched!" }),
    ]),
    el("div", { class: "hh-match-bar-track mb-3" }, [
      el("div", { class: "hh-match-bar-fill", style: `width:${match.score}%;background:${barColor};` }),
    ]),
    (match.reasons || []).length
      ? el("div", { class: "text-xs text-muted mb-3", text: match.reasons.join(" · ") })
      : null,
    el("div", { class: "flex gap-2 flex-wrap" }, [
      ...matched.map((s) => el("span", { class: "hh-chip hh-chip-success", text: `✓ ${s}` })),
      ...missing.map((m) =>
        el("span", {
          class: "hh-chip hh-chip-warning",
          text: `${m.is_required ? "Missing (Req): " : "Missing: "}${m.name}`,
        })
      ),
    ]),
  ]);
}

async function init() {
  await initUserPage();
  const slug = getQueryParams().slug;
  const host = document.getElementById("job-detail-host");
  if (!slug) {
    host.replaceChildren(createErrorState({ message: "Missing job slug in URL." }));
    return;
  }

  try {
    const [{ data: job }, { data: similar }] = await Promise.all([
      api.get(`/jobs/${encodeURIComponent(slug)}/`),
      api.get(`/jobs/${encodeURIComponent(slug)}/similar/`),
    ]);
    document.title = `${job.title} — ${job.company.name} | RALT Hiring`;
    injectJobPostingSchema(job);

    const saveBtn = el("button", {
      type: "button",
      class: `hh-btn ${job.is_saved ? "hh-btn-soft" : "hh-btn-outline"}`,
      text: job.is_saved ? "Saved" : "Save Job",
      onClick: async () => {
        if (!isAuthenticated()) {
          window.location.href = `/user/login.html?next=${encodeURIComponent(window.location.href)}`;
          return;
        }
        try {
          const { data } = await api.post(`/jobs/${encodeURIComponent(job.slug)}/save/`);
          job.is_saved = data.is_saved;
          saveBtn.textContent = data.is_saved ? "Saved" : "Save Job";
          toast.success(data.is_saved ? "Job saved." : "Removed from saved jobs.");
        } catch (err) {
          toast.error(err.message);
        }
      },
    });

    const applyBtn = el("button", {
      type: "button",
      class: "hh-btn hh-btn-primary",
      disabled: Boolean(job.has_applied),
      text: job.has_applied ? "Applied ✓" : "Apply Now",
      onClick: () =>
        openApplyModal(job, {
          onApplied: () => {
            job.has_applied = true;
            applyBtn.disabled = true;
            applyBtn.textContent = "Applied ✓";
          },
        }),
    });

    const shareBtn = el("button", {
      type: "button",
      class: "hh-btn hh-btn-outline",
      text: "Share",
      onClick: async () => {
        try {
          await navigator.clipboard.writeText(window.location.href);
          toast.success("Job link copied to clipboard!");
        } catch {
          toast.info(window.location.href);
        }
      },
    });

    const reportBtn = el("button", {
      type: "button",
      class: "hh-btn hh-btn-sm hh-btn-outline",
      style: "color:var(--hh-danger,#b91c1c);border-color:#fecaca;",
      text: "🚩 Report",
      onClick: () => {
        if (!isAuthenticated()) {
          window.location.href = `/user/login.html?next=${encodeURIComponent(window.location.href)}`;
          return;
        }
        const reasonSel = el("select", { class: "hh-select" }, [
          ["scam_fee", "Asking for Money / Fee"],
          ["fake_job", "Fake / Misleading Listing"],
          ["spam", "Spam / Duplicate"],
          ["inaccurate", "Inaccurate Information"],
          ["other", "Other"],
        ].map(([v, l]) => el("option", { value: v, text: l })));
        const detailsIn = el("textarea", { class: "hh-textarea", rows: "3", placeholder: "Describe what looked suspicious..." });
        const modal = openModal({
          title: `Report "${job.title}"`,
          body: el("div", { class: "flex flex-col gap-3" }, [
            el("div", {}, [el("label", { class: "hh-label", text: "Reason" }), reasonSel]),
            el("div", {}, [el("label", { class: "hh-label", text: "Details (optional)" }), detailsIn]),
          ]),
          footer: [
            el("button", { type: "button", class: "hh-btn hh-btn-outline", text: "Cancel", onClick: () => modal.close() }),
            el("button", {
              type: "button", class: "hh-btn hh-btn-danger", text: "Submit Report",
              onClick: async () => {
                try {
                  await api.post("/moderation/reports/", {
                    target_type: "job",
                    target_id: job.id,
                    reason: reasonSel.value,
                    details: detailsIn.value.trim(),
                  });
                  toast.success("Report submitted confidentially. Thank you!");
                  modal.close();
                } catch (err) { toast.error(err.message); }
              },
            }),
          ],
        });
      },
    });

    host.replaceChildren(
      el("article", { class: "hh-card", style: "padding:28px;" }, [
        el("div", { class: "flex justify-between flex-wrap gap-4 items-start" }, [
          el("div", { class: "flex gap-4 items-start" }, [
            el("div", {
              class: "hh-company-logo",
              style: `width:60px;height:60px;background:${getAvatarColor(job.company.name)};`,
              text: initials(job.company.name),
            }),
            el("div", {}, [
              el("h1", { style: "font-size:1.65rem;", text: job.title }),
              el("div", { class: "flex gap-2 items-center flex-wrap mt-2" }, [
                el("a", {
                  href: `/user/company-detail.html?slug=${encodeURIComponent(job.company.slug)}`,
                  class: "fw-600",
                  text: job.company.name,
                }),
                job.company.is_verified ? el("span", { class: "hh-chip hh-chip-success", text: `✓ ${job.company.verification_level === "kyc_verified" ? "KYC Verified" : job.company.verification_level === "domain_verified" ? "Domain Verified" : "Verified"}` }) : null,
                job.is_featured ? el("span", { class: "hh-chip hh-chip-primary", text: "Top Hiring" }) : null,
                job.is_urgent ? el("span", { class: "hh-chip hh-chip-danger", text: "Urgent" }) : null,
              ]),
            ]),
          ]),
          el("div", { class: "flex gap-2 flex-wrap" }, [saveBtn, shareBtn, reportBtn, applyBtn]),
        ]),
        el("div", { class: "hh-job-meta mt-4", style: "padding:14px 0;border-top:1px solid var(--hh-border);border-bottom:1px solid var(--hh-border);" }, [
          el("span", { text: `📍 ${job.location.city}, ${job.location.state}` }),
          el("span", { text: `💼 ${job.experience_min}–${job.experience_max} yrs` }),
          el("span", { text: `💰 ${job.salary_display}` }),
          el("span", { text: `🏢 ${job.work_mode_label}` }),
          el("span", { text: `⏱ ${job.job_type_label}` }),
          el("span", { text: `👥 ${job.openings} opening(s)` }),
          el("span", { text: `👁 ${job.views_count} views` }),
          el("span", { text: `Posted ${formatDate(job.published_at)}` }),
        ]),
        renderMatchCard(job.match),
        el("div", { class: "mt-4" }, [
          el("h3", { class: "mb-2", text: "Skills Required" }),
          el("div", { class: "flex gap-2 flex-wrap" }, (job.skills || []).map((s) => el("span", { class: "hh-chip hh-chip-primary", text: s }))),
        ]),
        el("div", { class: "mt-6" }, [el("h3", { class: "mb-2", text: "Role Overview" }), renderMultiline(job.description)]),
        el("div", { class: "mt-6" }, [el("h3", { class: "mb-2", text: "Requirements" }), renderMultiline(job.requirements)]),
        job.benefits ? el("div", { class: "mt-6" }, [el("h3", { class: "mb-2", text: "Benefits & Perks" }), renderMultiline(job.benefits)]) : null,
      ])
    );

    const simHost = document.getElementById("similar-jobs");
    clearChildren(simHost);
    (similar || []).forEach((s) => {
      simHost.append(
        createJobCard(s, {
          onApply: (j, btn) =>
            openApplyModal(j, {
              onApplied: () => {
                btn.disabled = true;
                btn.textContent = "Applied ✓";
              },
            }),
        })
      );
    });
  } catch (err) {
    host.replaceChildren(createErrorState({ message: err.message, onRetry: init }));
  }
}

init();
