/**
 * Accessible pagination bar synced with RALT Hiring API meta.
 */
import { el } from "../core/utils.js";

export function createPagination({ page, totalPages, onPageChange }) {
  if (!totalPages || totalPages <= 1) return el("div", { class: "hidden" });
  const nav = el("nav", { class: "hh-pagination", "aria-label": "Pagination" });

  nav.append(
    el("button", {
      type: "button",
      class: "hh-page-btn",
      disabled: page <= 1,
      text: "← Prev",
      onClick: () => onPageChange(page - 1),
    })
  );

  const start = Math.max(1, page - 2);
  const end = Math.min(totalPages, page + 2);
  for (let p = start; p <= end; p += 1) {
    nav.append(
      el("button", {
        type: "button",
        class: `hh-page-btn ${p === page ? "active" : ""}`,
        "aria-current": p === page ? "page" : null,
        text: String(p),
        onClick: () => onPageChange(p),
      })
    );
  }

  nav.append(
    el("button", {
      type: "button",
      class: "hh-page-btn",
      disabled: page >= totalPages,
      text: "Next →",
      onClick: () => onPageChange(page + 1),
    })
  );
  return nav;
}
