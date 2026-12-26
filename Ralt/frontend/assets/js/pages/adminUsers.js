import { createDataTable } from "../components/dataTable.js";
import { createPagination } from "../components/pagination.js";
import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { debounce, el, formatDate } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

let page = 1;
async function load() {
  const p = new URLSearchParams({ page: String(page), page_size: "15" });
  const q = document.getElementById("u-q").value.trim();
  const r = document.getElementById("u-role").value;
  if (q) p.set("q", q);
  if (r) p.set("role", r);
  const { data, meta } = await api.get(`/admin/users/?${p}`);
  document.getElementById("users-host").replaceChildren(
    createDataTable({
      rows: data,
      columns: [
        { label: "Name", render: (u) => u.full_name },
        { label: "Email", render: (u) => u.email },
        { label: "Role", render: (u) => el("span", { class: "hh-chip hh-chip-primary", text: u.role }) },
        { label: "Status", render: (u) => el("span", { class: `hh-chip ${u.is_blocked ? "hh-chip-danger" : "hh-chip-success"}`, text: u.is_blocked ? "Blocked" : "Active" }) },
        { label: "Joined", render: (u) => formatDate(u.created_at) },
        {
          label: "Action",
          render: (u) => el("button", {
            type: "button", class: `hh-btn hh-btn-sm ${u.is_blocked ? "hh-btn-outline" : "hh-btn-danger"}`,
            text: u.is_blocked ? "Unblock" : "Block",
            onClick: async () => {
              try {
                await api.post(`/admin/users/${u.id}/block/`, { is_blocked: !u.is_blocked, reason: u.is_blocked ? "" : "Admin action" });
                toast.success(u.is_blocked ? "User unblocked." : "User blocked.");
                load();
              } catch (err) { toast.error(err.message); }
            },
          }),
        },
      ],
    })
  );
  document.getElementById("users-pag").replaceChildren(createPagination({ page: meta.page, totalPages: meta.total_pages, onPageChange: (np) => { page = np; load(); } }));
}

(async () => {
  if (!(await initAdminPage(["moderator", "super_admin"]))) return;
  document.getElementById("u-q").addEventListener("input", debounce(() => { page = 1; load(); }, 300));
  document.getElementById("u-role").addEventListener("change", () => { page = 1; load(); });
  load();
})();
