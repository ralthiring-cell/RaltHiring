import { createPagination } from "../components/pagination.js";
import { createEmptyState, createErrorState } from "../components/ui.js";
import { api } from "../core/api.js";
import { clearChildren, debounce, el, getAvatarColor, initials } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

let page = 1;

async function load() {
  const grid = document.getElementById("companies-grid");
  const pag = document.getElementById("companies-pag");
  const q = document.getElementById("comp-q").value.trim();
  const ver = document.getElementById("comp-verified").checked;
  const params = new URLSearchParams({ page: String(page), page_size: "12" });
  if (q) params.set("q", q);
  if (ver) params.set("verified", "true");

  try {
    const { data, meta } = await api.get(`/companies/?${params}`, { skipAuth: true });
    clearChildren(grid);
    clearChildren(pag);
    if (!data.length) {
      grid.append(createEmptyState({ title: "No companies found", message: "Try another search term." }));
      return;
    }
    data.forEach((c) => {
      grid.append(
        el("a", { class: "hh-job-card", href: `/user/company-detail.html?slug=${encodeURIComponent(c.slug)}` }, [
          el("div", { class: "flex gap-3 items-center" }, [
            el("div", { class: "hh-company-logo", style: `background:${getAvatarColor(c.name)};`, text: initials(c.name) }),
            el("div", { style: "min-width:0;" }, [
              el("div", { class: "fw-700", style: "color:var(--hh-navy);", text: c.name }),
              el("div", { class: "text-xs text-muted", text: `${c.industry.name} · ${c.hq_location?.city || "India"}` }),
            ]),
          ]),
          el("p", { class: "text-sm text-muted", text: c.tagline || c.description || "" }),
          el("div", { class: "flex gap-2 flex-wrap items-center" }, [
            c.is_verified ? el("span", { class: "hh-chip hh-chip-success", text: "✓ Verified" }) : null,
            el("span", { class: "hh-chip hh-chip-warning", text: `★ ${c.avg_rating}` }),
            el("span", { class: "hh-chip hh-chip-primary", text: `${c.active_jobs_count} open jobs` }),
          ]),
        ])
      );
    });
    pag.append(createPagination({ page: meta.page, totalPages: meta.total_pages, onPageChange: (p) => { page = p; load(); } }));
  } catch (err) {
    grid.replaceChildren(createErrorState({ message: err.message, onRetry: load }));
  }
}

async function init() {
  await initUserPage();
  const d = debounce(() => { page = 1; load(); }, 300);
  document.getElementById("comp-q").addEventListener("input", d);
  document.getElementById("comp-verified").addEventListener("change", () => { page = 1; load(); });
  await load();
}

init();
