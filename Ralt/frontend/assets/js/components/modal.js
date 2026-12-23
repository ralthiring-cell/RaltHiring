/**
 * Focus-managed accessible modal & confirm dialog returning DOM controls.
 */
import { el } from "../core/utils.js";

export function openModal({ title, body, footer = null, onClose = null, maxWidth = "580px" }) {
  const prevFocus = document.activeElement;

  const close = () => {
    document.removeEventListener("keydown", onKeyDown);
    backdrop.remove();
    if (prevFocus && typeof prevFocus.focus === "function") prevFocus.focus();
    if (typeof onClose === "function") onClose();
  };

  const onKeyDown = (e) => {
    if (e.key === "Escape") close();
  };

  const closeBtn = el("button", {
    type: "button",
    class: "hh-icon-btn",
    "aria-label": "Close modal",
    text: "×",
    onClick: close,
  });

  const dialog = el(
    "div",
    {
      class: "hh-modal",
      role: "dialog",
      "aria-modal": "true",
      "aria-label": title,
      style: `max-width:${maxWidth}`,
    },
    [
      el("div", { class: "hh-modal-head" }, [el("h3", { text: title }), closeBtn]),
      el("div", { class: "hh-modal-body" }, body),
      footer ? el("div", { class: "hh-modal-foot" }, footer) : null,
    ]
  );

  const backdrop = el(
    "div",
    {
      class: "hh-modal-backdrop",
      onClick: (e) => {
        if (e.target === backdrop) close();
      },
    },
    dialog
  );

  document.addEventListener("keydown", onKeyDown);
  document.body.append(backdrop);
  const firstFocusable = dialog.querySelector("input, select, textarea, button:not([aria-label='Close modal'])");
  (firstFocusable || closeBtn).focus();

  return { close, dialog, backdrop };
}

export function confirmDialog({ title = "Please Confirm", message, confirmLabel = "Confirm", danger = false }) {
  return new Promise((resolve) => {
    let resolved = false;
    const finish = (val) => {
      if (!resolved) {
        resolved = true;
        modal.close();
        resolve(val);
      }
    };
    const modal = openModal({
      title,
      maxWidth: "420px",
      body: el("p", { class: "text-muted", text: message }),
      footer: [
        el("button", { type: "button", class: "hh-btn hh-btn-outline", text: "Cancel", onClick: () => finish(false) }),
        el("button", {
          type: "button",
          class: `hh-btn ${danger ? "hh-btn-danger" : "hh-btn-primary"}`,
          text: confirmLabel,
          onClick: () => finish(true),
        }),
      ],
      onClose: () => {
        if (!resolved) {
          resolved = true;
          resolve(false);
        }
      },
    });
  });
}
