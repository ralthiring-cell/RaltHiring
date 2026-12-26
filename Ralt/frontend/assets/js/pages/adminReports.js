import { createDataTable } from "../components/dataTable.js";
import { createStatCard } from "../components/statCard.js";
import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { clearChildren } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

async function load() {
  const s = document.getElementById("r-start").value;
  const e = document.getElementById("r-end").value;
  const params = new URLSearchParams();
  if (s) params.set("start_date", s);
  if (e) params.set("end_date", e);
  try {
    const { data } = await api.get(`/admin/reports/?${params}`);
    const k = document.getElementById("rep-kpis");
    clearChildren(k);
    k.append(
      createStatCard({ label: "Jobs Created", value: data.summary.jobs_created }),
      createStatCard({ label: "Jobs Published", value: data.summary.jobs_published, accent: "#16a34a" }),
      createStatCard({ label: "Applications", value: data.summary.applications_received, accent: "#7c3aed" })
    );
    if (data.summary.new_users !== null) k.append(createStatCard({ label: "New Users", value: data.summary.new_users, accent: "#0284c7" }));
    document.getElementById("rep-table").replaceChildren(
      createDataTable({ rows: data.jobs_by_department, columns: [{ label: "Department", key: "department" }, { label: "Jobs", key: "jobs" }] })
    );
  } catch (err) { toast.error(err.message); }
}

(async () => {
  if (!(await initAdminPage())) return;
  document.getElementById("rep-form").addEventListener("submit", (e) => { e.preventDefault(); load(); });
  load();
})();
