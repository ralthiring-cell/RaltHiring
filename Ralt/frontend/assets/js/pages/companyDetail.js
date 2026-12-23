import { openApplyModal } from "../components/applyModal.js";
import { createJobCard } from "../components/jobCard.js";
import { openModal } from "../components/modal.js";
import { toast } from "../components/toast.js";
import { createEmptyState, createErrorState, setButtonLoading } from "../components/ui.js";
import { api } from "../core/api.js";
import { isAuthenticated } from "../core/auth.js";
import { el, formatDate, getAvatarColor, getQueryParams, initials } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

function openReviewModal(slug) {
  if (!isAuthenticated()) {
    toast.info("Please log in to submit a review.");
    window.location.href = `/user/login.html?next=${encodeURIComponent(window.location.href)}`;
    return;
  }
  const rating = el("select", { class: "hh-select" }, [5, 4, 3, 2, 1].map((n) => el("option", { value: String(n), text: `${n} Star${n > 1 ? "s" : ""}` })));
  const title = el("input", { class: "hh-input", placeholder: "Summary title" });
  const role = el("input", { class: "hh-input", placeholder: "Your role (optional)" });
  const pros = el("textarea", { class: "hh-textarea", rows: "3", placeholder: "What did you enjoy?" });
  const cons = el("textarea", { class: "hh-textarea", rows: "3", placeholder: "What could improve?" });
  const errEl = el("div", { class: "hh-field-error mb-2" });
  const submit = el("button", { type: "button", class: "hh-btn hh-btn-primary", text: "Submit for Moderation" });

  const modal = openModal({
    title: "Write a Company Review",
    body: el("div", {}, [
      errEl,
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Rating" }), rating]),
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Title *" }), title]),
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Role" }), role]),
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Pros *" }), pros]),
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Cons *" }), cons]),
    ]),
    footer: [el("button", { type: "button", class: "hh-btn hh-btn-outline", text: "Cancel", onClick: () => modal.close() }), submit],
  });

  submit.addEventListener("click", async () => {
    errEl.textContent = "";
    setButtonLoading(submit, true);
    try {
      await api.post(`/companies/${encodeURIComponent(slug)}/reviews/`, {
        rating: Number(rating.value),
        title: title.value.trim(),
        employment_role: role.value.trim(),
        pros: pros.value.trim(),
        cons: cons.value.trim(),
      });
      toast.success("Review submitted! It will appear after moderator approval.");
      modal.close();
    } catch (err) {
      errEl.textContent = err.message;
    } finally {
      setButtonLoading(submit, false);
    }
  });
}

async function init() {
  await initUserPage();
  const slug = getQueryParams().slug;
  const header = document.getElementById("company-header");
  if (!slug) {
    header.replaceChildren(createErrorState({ message: "Missing company slug." }));
    return;
  }
  document.getElementById("btn-write-review").addEventListener("click", () => openReviewModal(slug));

  try {
    const [{ data: c }, { data: jobs }, { data: reviews }] = await Promise.all([
      api.get(`/companies/${encodeURIComponent(slug)}/`, { skipAuth: true }),
      api.get(`/jobs/?company=${encodeURIComponent(slug)}&page_size=12`),
      api.get(`/companies/${encodeURIComponent(slug)}/reviews/`, { skipAuth: true }),
    ]);
    document.title = `${c.name} — RALT Hiring`;
    header.replaceChildren(
      el("div", { class: "hh-card", style: "padding:24px;" }, [
        el("div", { class: "flex gap-4 items-center flex-wrap" }, [
          el("div", { class: "hh-company-logo", style: `width:64px;height:64px;background:${getAvatarColor(c.name)};`, text: initials(c.name) }),
          el("div", {}, [
            el("h1", { text: c.name }),
            el("div", { class: "flex gap-2 flex-wrap mt-2" }, [
              el("span", { class: "hh-chip", text: c.industry.name }),
              el("span", { class: "hh-chip", text: c.company_size }),
              el("span", { class: "hh-chip hh-chip-warning", text: `★ ${c.avg_rating} (${c.reviews_count} reviews)` }),
              c.is_verified ? el("span", { class: "hh-chip hh-chip-success", text: "✓ Verified" }) : null,
            ]),
          ]),
        ]),
        el("p", { class: "text-sm text-muted mt-4", text: c.description || c.tagline || "" }),
      ])
    );

    const jobsHost = document.getElementById("company-jobs");
    if (!jobs.length) jobsHost.append(createEmptyState({ title: "No open roles right now", message: "Check back later." }));
    else jobs.forEach((j) => jobsHost.append(createJobCard(j, { onApply: (job, btn) => openApplyModal(job, { onApplied: () => { btn.disabled = true; btn.textContent = "Applied ✓"; } }) })));

    const revHost = document.getElementById("company-reviews");
    if (!reviews.length) revHost.append(createEmptyState({ title: "No approved reviews yet", message: "Be the first to share your experience." }));
    else {
      reviews.forEach((r) => {
        revHost.append(
          el("div", { class: "hh-card", style: "padding:18px;" }, [
            el("div", { class: "flex justify-between flex-wrap gap-2" }, [
              el("strong", { text: r.title }),
              el("span", { class: "hh-chip hh-chip-warning", text: `★ ${r.rating}/5` }),
            ]),
            el("div", { class: "text-xs text-muted mt-1", text: `${r.author_name} · ${r.employment_role || "Employee"} · ${formatDate(r.created_at)}` }),
            el("p", { class: "text-sm mt-2", text: `Pros: ${String(r.pros).replace(/<[^>]*>/g, "")}` }),
            el("p", { class: "text-sm mt-1", text: `Cons: ${String(r.cons).replace(/<[^>]*>/g, "")}` }),
          ])
        );
      });
    }
  } catch (err) {
    header.replaceChildren(createErrorState({ message: err.message, onRetry: init }));
  }
}

init();
