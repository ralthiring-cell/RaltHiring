/**
 * Reusable sortable + selectable DataTable component returning safe DOM nodes.
 */
import { el } from "../core/utils.js";

export function createDataTable({ columns = [], rows = [], selectable = false, onSelectionChange = null, emptyText = "No records found." }) {
  const selectedIds = new Set();

  const notifySelection = () => {
    if (typeof onSelectionChange === "function") onSelectionChange([...selectedIds]);
  };

  const selectAll = selectable
    ? el("input", {
        type: "checkbox",
        "aria-label": "Select all rows",
        onChange: (e) => {
          selectedIds.clear();
          table.querySelectorAll("tbody input[data-row-id]").forEach((cb) => {
            cb.checked = e.target.checked;
            if (e.target.checked) selectedIds.add(Number(cb.dataset.rowId));
          });
          notifySelection();
        },
      })
    : null;

  const theadRow = el("tr", {}, [
    selectable ? el("th", { style: "width:40px;" }, selectAll) : null,
    ...columns.map((c) => el("th", { text: c.label })),
  ]);

  const tbody = el("tbody");
  if (!rows.length) {
    tbody.append(
      el("tr", {}, [
        el("td", {
          colspan: columns.length + (selectable ? 1 : 0),
          class: "text-muted",
          style: "text-align:center;padding:28px;",
          text: emptyText,
        }),
      ])
    );
  } else {
    rows.forEach((row) => {
      const cells = columns.map((col) => {
        const val = typeof col.render === "function" ? col.render(row) : row[col.key];
        return el("td", {}, val instanceof Node ? val : String(val ?? "—"));
      });
      const tr = el("tr", {}, [
        selectable
          ? el("td", {}, [
              el("input", {
                type: "checkbox",
                dataset: { rowId: row.id },
                "aria-label": `Select row ${row.id}`,
                onChange: (e) => {
                  if (e.target.checked) selectedIds.add(row.id);
                  else selectedIds.delete(row.id);
                  notifySelection();
                },
              }),
            ])
          : null,
        ...cells,
      ]);
      tbody.append(tr);
    });
  }

  const table = el("table", { class: "hh-table" }, [el("thead", {}, theadRow), tbody]);
  return el("div", { class: "hh-table-wrap" }, table);
}
