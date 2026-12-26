/**
 * Small reusable UI primitives (empty/error states, button loading state, tabs).
 */
import { el } from "../core/utils.js";

export function createEmptyState({ title = "Nothing found", message = "Try adjusting your filters.", actionLabel = "", onAction = null }) {
  return el("div", { class: "hh-state-box" }, [
    el("div", { style: "font-size:2rem;", "aria-hidden": "true", text: "🔍" }),
    el("h3", { text: title }),
    el("p", { class: "text-sm text-muted", text: message }),
    actionLabel && onAction
      ? el("button", { type: "button", class: "hh-btn hh-btn-primary hh-btn-sm", text: actionLabel, onClick: onAction })
      : null,
  ]);
}

export function createErrorState({ message = "Could not load data.", onRetry = null }) {
  return el("div", { class: "hh-state-box", role: "alert" }, [
    el("div", { style: "font-size:2rem;", "aria-hidden": "true", text: "⚠️" }),
    el("h3", { text: "Something went wrong" }),
    el("p", { class: "text-sm text-muted", text: message }),
    onRetry
      ? el("button", { type: "button", class: "hh-btn hh-btn-outline hh-btn-sm", text: "Retry", onClick: onRetry })
      : null,
  ]);
}

export function setButtonLoading(btn, loading, loadingLabel = "Please wait...") {
  if (!btn) return;
  if (loading) {
    btn.dataset.origText = btn.textContent;
    btn.textContent = loadingLabel;
    btn.disabled = true;
    btn.classList.add("is-loading");
  } else {
    btn.textContent = btn.dataset.origText || btn.textContent;
    btn.disabled = false;
    btn.classList.remove("is-loading");
  }
}

export function createTabs({ items = [], activeKey, onSelect }) {
  return el(
    "div",
    { class: "hh-tabs", role: "tablist" },
    items.map((item) =>
      el("button", {
        type: "button",
        role: "tab",
        class: `hh-tab ${item.key === activeKey ? "active" : ""}`,
        "aria-selected": String(item.key === activeKey),
        text: item.label,
        onClick: () => onSelect(item.key),
      })
    )
  );
}
