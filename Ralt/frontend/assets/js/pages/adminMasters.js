import { createDataTable } from "../components/dataTable.js";
import { toast } from "../components/toast.js";
import { createTabs } from "../components/ui.js";
import { api } from "../core/api.js";
import { MASTER_CACHE_KEY } from "../core/config.js";
import { el } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

const RESOURCES = [
  { key: "industries", label: "Industries" },
  { key: "departments", label: "Departments" },
  { key: "skills", label: "Skills" },
  { key: "locations", label: "Locations" },
  { key: "education-levels", label: "Education" },
];
let current = "industries";

async function load() {
  const { data } = await api.get(`/admin/masters/${current}/`);
  document.getElementById("master-host").replaceChildren(
    createDataTable({
      rows: data,
      columns: [
        { label: "ID", key: "id" },
        { label: "Name / City", render: (r) => r.name || r.city },
        { label: "Slug", key: "slug" },
        { label: "Active", render: (r) => (r.is_active ? "Yes" : "No") },
        {
          label: "Delete",
          render: (r) => el("button", {
            type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Delete",
            onClick: async () => { await api.delete(`/admin/masters/${current}/${r.id}/`); localStorage.removeItem(MASTER_CACHE_KEY); toast.info("Deleted."); load(); },
          }),
        },
      ],
    })
  );
}

(async () => {
  if (!(await initAdminPage(["moderator", "super_admin"]))) return;
  const tabHost = document.getElementById("master-tabs");
  const drawTabs = () => tabHost.replaceChildren(createTabs({ items: RESOURCES, activeKey: current, onSelect: (k) => { current = k; drawTabs(); load(); } }));
  drawTabs();
  document.getElementById("master-add-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const n = document.getElementById("m-name").value.trim();
    const ex = document.getElementById("m-extra").value.trim();
    const body = current === "locations" ? { city: n, state: ex || "India" } : current === "skills" ? { name: n, category: ex || "general" } : { name: n };
    try {
      await api.post(`/admin/masters/${current}/`, body);
      localStorage.removeItem(MASTER_CACHE_KEY);
      e.target.reset();
      toast.success("Added!");
      load();
    } catch (err) { toast.error(err.message); }
  });
  load();
})();
