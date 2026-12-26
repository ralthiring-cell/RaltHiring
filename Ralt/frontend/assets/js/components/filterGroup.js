/**
 * Collapsible sidebar FilterGroup component with live facet counts.
 */
import { el } from "../core/utils.js";

export function createFilterGroup({ title, name, options = [], selected = [], type = "checkbox", defaultOpen = true, onChange }) {
  let open = defaultOpen;
  const optionsWrap = el("div", { class: `hh-filter-options ${open ? "" : "hidden"}` });
  const caret = el("span", { text: open ? "−" : "+", "aria-hidden": "true" });

  const toggleBtn = el(
    "button",
    {
      type: "button",
      class: "hh-filter-toggle",
      "aria-expanded": String(open),
      onClick: () => {
        open = !open;
        optionsWrap.classList.toggle("hidden", !open);
        caret.textContent = open ? "−" : "+";
        toggleBtn.setAttribute("aria-expanded", String(open));
      },
    },
    [el("span", { text: title }), caret]
  );

  const selectedSet = new Set(Array.isArray(selected) ? selected : [selected].filter(Boolean));
  options.forEach((opt) => {
    const val = String(opt.value ?? opt.slug ?? opt.days ?? "");
    const input = el("input", {
      type,
      name,
      value: val,
      checked: selectedSet.has(val),
      onChange: () => {
        if (type === "radio") {
          onChange(val);
        } else {
          const checkedVals = [...optionsWrap.querySelectorAll("input:checked")].map((i) => i.value);
          onChange(checkedVals);
        }
      },
    });
    optionsWrap.append(
      el("label", { class: "hh-filter-option" }, [
        el("span", { class: "flex items-center gap-2" }, [input, el("span", { text: opt.label || val })]),
        opt.count !== undefined ? el("span", { class: "hh-filter-count", text: String(opt.count) }) : null,
      ])
    );
  });

  if (!options.length) {
    optionsWrap.append(el("span", { class: "text-xs text-muted", text: "No options" }));
  }

  return el("div", { class: "hh-filter-group" }, [toggleBtn, optionsWrap]);
}
