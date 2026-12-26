import { createStatCard } from "../components/statCard.js";
import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { clearChildren } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

const charts = {};

function renderChart(id, config) {
  if (typeof window.Chart === "undefined") return;
  if (charts[id]) charts[id].destroy();
  const ctx = document.getElementById(id);
  if (ctx) charts[id] = new window.Chart(ctx, config);
}

async function load(days = 14) {
  try {
    const { data } = await api.get(`/admin/dashboard/?days=${days}`);
    document.getElementById("scope-label").textContent =
      data.scope === "platform" ? "Platform-wide analytics" : "Your company analytics";

    const k = data.kpis;
    const grid = document.getElementById("kpi-grid");
    clearChildren(grid);
    grid.append(
      createStatCard({ label: "Published Jobs", value: k.published_jobs, subtext: `${k.total_jobs} total` }),
      createStatCard({ label: "Applications", value: k.total_applications, accent: "#7c3aed" }),
      createStatCard({ label: "Shortlisted", value: k.shortlisted_count, accent: "#0284c7" }),
      createStatCard({ label: "Interviews", value: k.interview_count, accent: "#d97706" }),
      createStatCard({ label: "Offers", value: k.offered_count, accent: "#16a34a" })
    );
    if (k.total_users !== undefined) {
      grid.append(createStatCard({ label: "Total Users", value: k.total_users, subtext: `${k.total_seekers} job seekers` }));
      grid.append(createStatCard({ label: "Companies", value: k.total_companies, subtext: `${k.verified_companies} verified` }));
    }

    renderChart("chart-apps", {
      type: "line",
      data: {
        labels: data.applications_per_day.map((r) => r.date.slice(5)),
        datasets: [{ label: "Applications", data: data.applications_per_day.map((r) => r.count), borderColor: "#2563eb", backgroundColor: "rgba(37,99,235,0.12)", fill: true, tension: 0.35 }],
      },
      options: { responsive: true, plugins: { legend: { display: false } } },
    });

    renderChart("chart-industry", {
      type: "doughnut",
      data: {
        labels: data.jobs_by_industry.map((r) => r.industry),
        datasets: [{ data: data.jobs_by_industry.map((r) => r.count), backgroundColor: ["#2563eb", "#7c3aed", "#0284c7", "#16a34a", "#d97706", "#dc2626", "#0f766e", "#64748b"] }],
      },
      options: { responsive: true },
    });

    renderChart("chart-funnel", {
      type: "bar",
      data: {
        labels: data.pipeline_funnel.map((r) => r.label),
        datasets: [{ label: "Candidates", data: data.pipeline_funnel.map((r) => r.count), backgroundColor: "#2563eb", borderRadius: 6 }],
      },
      options: { responsive: true, plugins: { legend: { display: false } } },
    });
  } catch (err) {
    toast.error(err.message);
  }
}

(async () => {
  if (!(await initAdminPage())) return;
  document.getElementById("range-days").addEventListener("change", (e) => load(Number(e.target.value)));
  load(14);
})();
