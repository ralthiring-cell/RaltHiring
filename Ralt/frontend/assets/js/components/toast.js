/**
 * Accessible ARIA-live toast notifications.
 */
import { el } from "../core/utils.js";

let stackEl = null;

function ensureStack() {
  if (!stackEl || !document.body.contains(stackEl)) {
    stackEl = el("div", { class: "hh-toast-stack", role: "region", "aria-live": "polite", "aria-label": "Notifications" });
    document.body.append(stackEl);
  }
  return stackEl;
}

export function showToast(message, type = "info", durationMs = 4000) {
  const stack = ensureStack();
  const closeBtn = el("button", {
    class: "hh-btn hh-btn-sm",
    type: "button",
    "aria-label": "Dismiss notification",
    text: "×",
    style: "padding:0 6px;background:transparent;",
    onClick: () => node.remove(),
  });
  const node = el("div", { class: `hh-toast ${type}`, role: "status" }, [
    el("span", { text: String(message || "") }),
    closeBtn,
  ]);
  stack.append(node);
  if (durationMs > 0) {
    setTimeout(() => node.remove(), durationMs);
  }
  return node;
}

export const toast = {
  success: (msg) => showToast(msg, "success"),
  error: (msg) => showToast(msg, "error", 5500),
  warning: (msg) => showToast(msg, "warning"),
  info: (msg) => showToast(msg, "info"),
};
