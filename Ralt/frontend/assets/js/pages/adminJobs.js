import { createDataTable } from "../components/dataTable.js";
import { confirmDialog } from "../components/modal.js";
import { createPagination } from "../components/pagination.js";
import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { debounce, el, formatDate } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

let page = 1;
let selectedIds = [];

async function runBulk(action) {
  if (!selectedIds.length) { toast.warning("Select at least one job."); return; }
  if (action === "delete" && !(await confirmDialog({ title: "Delete Jobs", message: `Soft delete ${selectedIds.length} selected job(s)?`, danger: true }))) return;
  try {
    const { data } = await api.post("/admin/jobs/bulk/", { job_ids: selectedIds, action });
    toast.success(`${data.affected_count} job(s) updated (${action}).`);
    selectedIds = [];
    load();
  } catch (err) { toast.error(err.message); }
}

async function load() {
  const params = new URLSearchParams({ page: String(page), page_size: "12" });
  const q = document.getElementById("aj-q").value.trim();
  const st = document.getElementById("aj-status").value;
  if (q) params.set("q", q);
  if (st) params.set("status", st);
  const { data, meta } = await api.get(`/admin/jobs/?${params}`);

  const host = document.getElementById("jobs-table-host");
  host.replaceChildren(
    createDataTable({
      selectable: true,
      onSelectionChange: (ids) => { selectedIds = ids; },
      rows: data,
      columns: [
        { label: "Title", render: (r) => el("a", { class: "fw-600", href: `/admin/job-form.html?id=${r.id}`, text: r.title }) },
        { label: "Company", render: (r) => r.company?.name || "" },
        { label: "Location", render: (r) => r.location?.city || "" },
        { label: "Status", render: (r) => el("span", { class: `hh-chip ${r.status === "published" ? "hh-chip-success" : "hh-chip"}`, text: r.status_label }) },
        { label: "Apps", render: (r) => String(r.applications_count) },
        { label: "Posted", render: (r) => formatDate(r.published_at || r.created_at) },
        {
          label: "Actions",
          render: (r) =>
            el("div", { class: "flex gap-1" }, [
              el("a", { class: "hh-btn hh-btn-sm hh-btn-outline", href: `/admin/job-form.html?id=${r.id}`, text: "Edit" }),
              el("button", {
                type: "button", class: "hh-btn hh-btn-sm hh-btn-soft", text: "Duplicate",
                onClick: async () => { await api.post(`/admin/jobs/${r.id}/duplicate/`); toast.success("Duplicated as draft."); load(); },
              }),
            ]),
        },
      ],
    })
  );
  document.getElementById("jobs-pag").replaceChildren(
    createPagination({ page: meta.page, totalPages: meta.total_pages, onPageChange: (p) => { page = p; load(); } })
  );
}

(async () => {
  if (!(await initAdminPage())) return;
  document.getElementById("aj-q").addEventListener("input", debounce(() => { page = 1; load(); }, 300));
  document.getElementById("aj-status").addEventListener("change", () => { page = 1; load(); });
  document.getElementById("bulk-pub").addEventListener("click", () => runBulk("publish"));
  document.getElementById("bulk-close").addEventListener("click", () => runBulk("close"));
  document.getElementById("bulk-del").addEventListener("click", () => runBulk("delete"));
  load();
})();
