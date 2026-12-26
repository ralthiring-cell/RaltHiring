import { openApplyModal } from "../components/applyModal.js";
import { createPagination } from "../components/pagination.js";
import { createSkeletonList } from "../components/skeleton.js";
import { toast } from "../components/toast.js";
import { createEmptyState, createErrorState, setButtonLoading } from "../components/ui.js";
import { api } from "../core/api.js";
import { isAuthenticated } from "../core/auth.js";
import {
  buildQueryString,
  clearChildren,
  debounce,
  el,
  getAvatarColor,
  getQueryParams,
  initials,
  replaceQueryParams,
  timeAgo,
} from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

const toArray = (v) => (!v ? [] : Array.isArray(v) ? v : String(v).split(",").filter(Boolean));
let filters = {};
let facets = null;
let abortCtrl = null;
let selectedBatch = new Map(); // slug -> job
let activeTab = "all";

const MAX_BATCH_APPLY = 8;

function updateBatchBar() {
  const count = selectedBatch.size;
  const bar = document.getElementById("jobs-sticky-bar");
  const btn = document.getElementById("btn-batch-apply");
  const clearBtn = document.getElementById("btn-batch-clear");
  const hint = document.getElementById("batch-hint");
  btn.disabled = count === 0;
  btn.textContent = count > 0 ? `Apply (${count})` : "Apply";
  if (bar) bar.classList.toggle("has-selection", count > 0);
  if (clearBtn) clearBtn.classList.toggle("hidden", count === 0);
  hint.textContent =
    count > 0
      ? `${count} of ${MAX_BATCH_APPLY} job(s) selected`
      : `You can select up to ${MAX_BATCH_APPLY} jobs to apply`;
}

function buildRecCard(job) {
  const check = el("input", {
    type: "checkbox",
    disabled: Boolean(job.has_applied),
    checked: selectedBatch.has(job.slug),
    "aria-label": `Select ${job.title}`,
    style: "width:17px;height:17px;accent-color:var(--nh-blue);cursor:pointer;margin-top:4px;flex-shrink:0;",
    onChange: () => {
      if (check.checked) {
        if (selectedBatch.size >= MAX_BATCH_APPLY) {
          check.checked = false;
          toast.warning(`You can select up to ${MAX_BATCH_APPLY} jobs at a time.`);
          return;
        }
        selectedBatch.set(job.slug, job);
      } else {
        selectedBatch.delete(job.slug);
      }
      updateBatchBar();
    },
  });

  const saveBtn = el("button", {
    type: "button",
    class: "text-sm fw-600",
    style: `border:0;background:none;cursor:pointer;color:${job.is_saved ? "var(--nh-blue)" : "var(--nh-sub)"};`,
    text: job.is_saved ? "🔖 Saved" : "🔖 Save",
    onClick: async () => {
      if (!isAuthenticated()) {
        window.location.href = `/user/login.html?next=${encodeURIComponent(window.location.href)}`;
        return;
      }
      const prev = Boolean(job.is_saved);
      job.is_saved = !prev;
      saveBtn.textContent = job.is_saved ? "🔖 Saved" : "🔖 Save";
      try {
        const { data } = await api.post(`/jobs/${encodeURIComponent(job.slug)}/save/`);
        job.is_saved = data.is_saved;
        saveBtn.textContent = data.is_saved ? "🔖 Saved" : "🔖 Save";
      } catch (err) {
        job.is_saved = prev;
        saveBtn.textContent = prev ? "🔖 Saved" : "🔖 Save";
        toast.error(err.message);
      }
    },
  });

  const applyBtn = el("button", {
    type: "button",
    class: job.has_applied ? "hh-btn hh-btn-sm hh-btn-outline" : "nh-blue-pill",
    style: job.has_applied ? "border-radius:999px;" : "padding:6px 16px;font-size:0.82rem;",
    disabled: Boolean(job.has_applied),
    text: job.has_applied ? "Applied ✓" : "Apply",
    onClick: () =>
      openApplyModal(job, {
        onApplied: () => {
          job.has_applied = true;
          selectedBatch.delete(job.slug);
          check.checked = false;
          check.disabled = true;
          updateBatchBar();
          applyBtn.disabled = true;
          applyBtn.className = "hh-btn hh-btn-sm hh-btn-outline";
          applyBtn.textContent = "Applied ✓";
        },
      }),
  });

  const skillsText = (job.skills || []).join(" · ");
  const expText = `${job.experience_min}–${job.experience_max} Yrs`;
  const salText = job.salary_display || "Not disclosed";

  return el("article", { class: "nh-rec-card" }, [
    el("div", { class: "nh-rec-head" }, [
      el("div", { class: "flex gap-3 items-start", style: "min-width:0;flex:1;" }, [
        check,
        el("div", { style: "min-width:0;" }, [
          el("a", {
            href: `/user/job-detail.html?slug=${encodeURIComponent(job.slug)}`,
            class: "fw-700",
            style: "font-size:1.08rem;color:var(--nh-ink);",
            text: job.title,
          }),
          el("div", { class: "flex items-center gap-2 flex-wrap text-sm mt-1", style: "color:var(--nh-sub);" }, [
            el("a", { href: `/user/company-detail.html?slug=${encodeURIComponent(job.company.slug)}`, style: "color:var(--nh-sub);font-weight:500;", text: job.company.name }),
            el("span", { style: "color:#d97706;font-weight:600;", text: `★ ${job.company.avg_rating || "4.1"}` }),
            job.company.is_verified ? el("span", { class: "hh-chip hh-chip-success", text: "✓ Verified" }) : null,
            job.match && typeof job.match.score === "number"
              ? el("span", {
                  class: `hh-match-pill hh-match-${job.match.tier || "good"}`,
                  title: (job.match.reasons || []).join(" · "),
                  text: `✦ ${job.match.score}% Match`,
                })
              : null,
            job.is_urgent ? el("span", { class: "hh-chip hh-chip-danger", text: "Urgent" }) : null,
          ]),
        ]),
      ]),
      el("div", { class: "nh-rec-logo", style: `background:${getAvatarColor(job.company.name)};`, text: initials(job.company.name) }),
    ]),
    el("div", { class: "nh-rec-meta" }, [
      el("span", { text: `💼 ${expText}` }),
      el("span", { text: `₹ ${salText}` }),
      el("span", { text: `📍 ${job.location.city}` }),
      el("span", { text: `🏢 ${job.work_mode_label}` }),
    ]),
    skillsText ? el("div", { class: "nh-dot-skills", text: skillsText }) : null,
    el("div", { class: "flex justify-between items-center mt-1", style: "padding-top:10px;border-top:1px solid var(--nh-card-border);" }, [
      el("span", { class: "text-xs text-muted", text: timeAgo(job.published_at) }),
      el("div", { class: "flex items-center gap-4" }, [saveBtn, applyBtn]),
    ]),
  ]);
}

function renderPrefPillGroup(title, key, options) {
  const activeSet = new Set(toArray(filters[key]));
  return el("div", { class: "mb-4" }, [
    el("div", { class: "text-xs fw-700 text-muted mb-2", text: title }),
    el(
      "div",
      { class: "flex flex-wrap gap-2" },
      options.slice(0, 12).map((opt) => {
        const val = String(opt.value ?? opt.slug);
        return el("button", {
          type: "button",
          class: `nh-pref-pill ${activeSet.has(val) ? "active" : ""}`,
          text: opt.count !== undefined ? `${opt.label} (${opt.count})` : opt.label,
          onClick: () => {
            if (activeSet.has(val)) activeSet.delete(val);
            else activeSet.add(val);
            filters[key] = [...activeSet];
            filters.page = 1;
            renderPrefGroups();
            fetchJobs();
          },
        });
      })
    ),
  ]);
}

function renderPrefGroups() {
  const host = document.getElementById("pref-groups");
  clearChildren(host);
  if (!facets) return;
  host.append(
    renderPrefPillGroup("Work mode", "work_mode", facets.work_modes || []),
    renderPrefPillGroup("Preferred location", "location", facets.locations || []),
    renderPrefPillGroup("Experience level", "experience_level", facets.experience_levels || []),
    renderPrefPillGroup("Job type", "job_type", facets.job_types || []),
    renderPrefPillGroup("Key skills", "skills", (facets.top_skills || []).slice(0, 10))
  );
}

function renderTabs() {
  const host = document.getElementById("rec-tabs");
  const tabs = [
    { key: "all", label: `All (${facets?.total_live_jobs ?? "…"})` },
    { key: "featured", label: "Top Hiring" },
    { key: "remote", label: "Remote" },
    { key: "urgent", label: "Urgent" },
  ];
  host.replaceChildren(
    ...tabs.map((t) =>
      el("button", {
        type: "button",
        class: `nh-tab-btn ${activeTab === t.key ? "active" : ""}`,
        text: t.label,
        onClick: () => {
          activeTab = t.key;
          filters.featured = t.key === "featured" ? "true" : "";
          filters.urgent = t.key === "urgent" ? "true" : "";
          filters.work_mode = t.key === "remote" ? ["remote"] : [];
          filters.page = 1;
          renderTabs();
          renderPrefGroups();
          fetchJobs();
        },
      })
    )
  );
}

async function fetchJobs() {
  if (abortCtrl) abortCtrl.abort();
  abortCtrl = new AbortController();
  replaceQueryParams(filters);

  const listEl = document.getElementById("jobs-list");
  const summaryEl = document.getElementById("result-summary");
  const pagEl = document.getElementById("jobs-pagination");
  listEl.replaceChildren(createSkeletonList(4));
  clearChildren(pagEl);

  try {
    const { data, meta } = await api.get(`/jobs/?${buildQueryString(filters)}`, { signal: abortCtrl.signal });
    const total = meta.total || 0;
    const start = total ? (meta.page - 1) * meta.page_size + 1 : 0;
    const end = Math.min(total, meta.page * meta.page_size);
    summaryEl.textContent = total ? `Showing ${start}–${end} of ${total} matching jobs` : "No jobs match your filters";

    clearChildren(listEl);
    if (!data.length) {
      listEl.append(createEmptyState({ title: "No matching jobs", message: "Try clearing one or more preference pills.", actionLabel: "Clear All", onAction: clearAll }));
      return;
    }
    data.forEach((j) => listEl.append(buildRecCard(j)));
    pagEl.append(createPagination({ page: meta.page, totalPages: meta.total_pages, onPageChange: (p) => { filters.page = p; fetchJobs(); window.scrollTo({ top: 0, behavior: "smooth" }); } }));
  } catch (err) {
    if (err.name === "AbortError") return;
    listEl.replaceChildren(createErrorState({ message: err.message, onRetry: fetchJobs }));
  }
}

function clearAll() {
  activeTab = "all";
  filters = { q: "", location: [], work_mode: [], job_type: [], experience_level: [], skills: [], salary_min: "", featured: "", urgent: "", sort: "relevance", page: 1, page_size: 10 };
  document.getElementById("f-q").value = "";
  document.getElementById("f-salary-min").value = "";
  document.getElementById("f-sort").value = "relevance";
  renderTabs();
  renderPrefGroups();
  fetchJobs();
}

async function handleBatchApply() {
  if (!isAuthenticated()) {
    toast.info("Please log in to apply.");
    window.location.href = `/user/login.html?next=${encodeURIComponent(window.location.href)}`;
    return;
  }
  const btn = document.getElementById("btn-batch-apply");
  setButtonLoading(btn, true, "Applying...");
  try {
    const { data: resumes } = await api.get("/profiles/me/resumes/");
    const defaultResume = resumes.find((r) => r.is_default) || resumes[0];
    if (!defaultResume) {
      toast.error("Please upload a default resume on your Profile page first.");
      return;
    }
    let ok = 0;
    let skipped = 0;
    for (const job of selectedBatch.values()) {
      try {
        await api.post("/applications/", { job_slug: job.slug, resume_id: defaultResume.id });
        ok += 1;
      } catch {
        skipped += 1;
      }
    }
    selectedBatch.clear();
    updateBatchBar();
    toast.success(`Applied to ${ok} job(s)${skipped ? ` (${skipped} skipped — may need screening answers or already applied)` : ""}.`);
    fetchJobs();
  } catch (err) {
    toast.error(err.message);
  } finally {
    setButtonLoading(btn, false);
    updateBatchBar();
  }
}

async function init() {
  await initUserPage();
  const stickyBar = document.getElementById("jobs-sticky-bar");
  if (stickyBar) {
    const syncBarHeight = () => {
      document.documentElement.style.setProperty("--jobs-bar-h", `${stickyBar.offsetHeight}px`);
    };
    syncBarHeight();
    if (window.ResizeObserver) new ResizeObserver(syncBarHeight).observe(stickyBar);
  }
  const qp = getQueryParams();
  filters = {
    q: qp.q || "",
    location: toArray(qp.location),
    work_mode: toArray(qp.work_mode),
    job_type: toArray(qp.job_type),
    experience_level: toArray(qp.experience_level),
    skills: toArray(qp.skills),
    salary_min: qp.salary_min || "",
    featured: qp.featured || "",
    urgent: qp.urgent || "",
    sort: qp.sort || "relevance",
    page: Number(qp.page || 1),
    page_size: 10,
  };
  if (filters.featured) activeTab = "featured";
  else if (filters.urgent) activeTab = "urgent";
  else if (filters.work_mode.length === 1 && filters.work_mode[0] === "remote") activeTab = "remote";

  document.getElementById("f-q").value = filters.q;
  document.getElementById("f-salary-min").value = filters.salary_min;
  document.getElementById("f-sort").value = filters.sort;

  const deb = debounce(() => {
    filters.q = document.getElementById("f-q").value.trim();
    filters.salary_min = document.getElementById("f-salary-min").value.trim();
    filters.page = 1;
    fetchJobs();
  }, 300);
  document.getElementById("f-q").addEventListener("input", deb);
  document.getElementById("f-salary-min").addEventListener("input", deb);
  document.getElementById("f-sort").addEventListener("change", (e) => { filters.sort = e.target.value; filters.page = 1; fetchJobs(); });
  document.getElementById("btn-clear-all").addEventListener("click", clearAll);
  document.getElementById("btn-batch-apply").addEventListener("click", handleBatchApply);
  document.getElementById("btn-batch-clear")?.addEventListener("click", () => {
    selectedBatch.clear();
    document.querySelectorAll("#jobs-list input[type='checkbox']").forEach((cb) => {
      if (!cb.disabled) cb.checked = false;
    });
    updateBatchBar();
  });

  try {
    const { data } = await api.get("/jobs/facets/", { skipAuth: true });
    facets = data;
  } catch { /* ignore */ }
  renderTabs();
  renderPrefGroups();
  updateBatchBar();
  fetchJobs();
}

init();
