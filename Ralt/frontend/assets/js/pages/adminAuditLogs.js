import { createDataTable } from "../components/dataTable.js";
import { createPagination } from "../components/pagination.js";
import { api } from "../core/api.js";
import { debounce, formatDate } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

let page = 1;
async function load() {
  const p = new URLSearchParams({ page: String(page), page_size: "20" });
  const a = document.getElementById("al-action").value.trim();
  if (a) p.set("action", a);
  const { data, meta } = await api.get(`/admin/audit-logs/?${p}`);
  document.getElementById("audit-host").replaceChildren(
    createDataTable({
      rows: data,
      columns: [
        { label: "When", render: (r) => formatDate(r.created_at) },
        { label: "Action", key: "action" },
        { label: "Actor", render: (r) => r.actor_email || "System" },
        { label: "Entity", render: (r) => `${r.entity_type}:${r.entity_id}` },
        { label: "Description", key: "description" },
        { label: "IP", render: (r) => r.ip_address || "—" },
      ],
    })
  );
  document.getElementById("audit-pag").replaceChildren(createPagination({ page: meta.page, totalPages: meta.total_pages, onPageChange: (np) => { page = np; load(); } }));
}

(async () => {
  if (!(await initAdminPage(["moderator", "super_admin"]))) return;
  document.getElementById("al-action").addEventListener("input", debounce(() => { page = 1; load(); }, 300));
  load();
})();
