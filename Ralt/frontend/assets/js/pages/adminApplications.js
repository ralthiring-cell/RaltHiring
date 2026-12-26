import { createDataTable } from "../components/dataTable.js";
import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { el, formatDate } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

const STAGES = [
  { key: "applied", label: "Applied" },
  { key: "viewed", label: "Viewed" },
  { key: "shortlisted", label: "Shortlisted" },
  { key: "interview", label: "Interview" },
  { key: "offered", label: "Offered" },
  { key: "rejected", label: "Rejected" },
];

let mode = "kanban";
let apps = [];

async function exportFile(fmt) {
  try {
    const blob = await api.downloadBlob(`/admin/applications/export/?format=${fmt}`);
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `hirehub_applications.${fmt}`;
    a.click();
    URL.revokeObjectURL(url);
    toast.success(`Exported ${fmt.toUpperCase()}!`);
  } catch (err) { toast.error(err.message); }
}

function renderKanban(host) {
  const board = el("div", { class: "hh-kanban" });
  STAGES.forEach((stage) => {
    const colApps = apps.filter((a) => a.status === stage.key);
    const col = el(
      "div",
      {
        class: "hh-kanban-col",
        dataset: { stage: stage.key },
        onDragover: (e) => { e.preventDefault(); col.classList.add("is-over"); },
        onDragleave: () => col.classList.remove("is-over"),
        onDrop: async (e) => {
          e.preventDefault();
          col.classList.remove("is-over");
          const appId = Number(e.dataTransfer.getData("text/plain"));
          if (!appId) return;
          try {
            await api.post(`/admin/applications/${appId}/status/`, { status: stage.key, note: `Moved to ${stage.label} via Kanban.` });
            toast.success(`Moved to ${stage.label}.`);
            load();
          } catch (err) { toast.error(err.message); }
        },
      },
      [
        el("div", { class: "flex justify-between items-center mb-1" }, [
          el("strong", { class: "text-sm", text: stage.label }),
          el("span", { class: "hh-chip", text: String(colApps.length) }),
        ]),
        ...colApps.map((a) =>
          el("div", {
            class: "hh-kanban-card",
            draggable: "true",
            onDragstart: (e) => e.dataTransfer.setData("text/plain", String(a.id)),
          }, [
            el("a", { class: "fw-700 text-sm", href: `/admin/application-detail.html?id=${a.id}`, text: a.candidate.full_name }),
            el("div", { class: "text-xs text-muted mt-1", text: a.job.title }),
            el("div", { class: "flex gap-1 flex-wrap mt-1" }, [
              a.match ? el("span", { class: `hh-match-pill hh-match-${a.match.tier || "good"}`, style: "font-size:0.68rem;padding:2px 7px;", text: `${a.match.score}%` }) : null,
              ...((a.candidate.verified_badges || []).slice(0, 2).map((b) => el("span", { class: "hh-badge-verified", style: "font-size:0.66rem;padding:1px 6px;", text: `✓ ${b.skill_name}` }))),
            ]),
            el("div", { class: "text-xs text-muted mt-1", text: `Applied ${formatDate(a.created_at)}` }),
          ])
        ),
      ]
    );
    board.append(col);
  });
  host.replaceChildren(board);
}

function renderTable(host) {
  host.replaceChildren(
    createDataTable({
      rows: apps,
      columns: [
        { label: "Candidate", render: (r) => el("a", { class: "fw-600", href: `/admin/application-detail.html?id=${r.id}`, text: r.candidate.full_name }) },
        { label: "Email", render: (r) => r.candidate.email },
        { label: "Job", render: (r) => r.job.title },
        { label: "Match", render: (r) => r.match ? el("span", { class: `hh-match-pill hh-match-${r.match.tier || "good"}`, text: `${r.match.score}%` }) : "—" },
        { label: "Verified Skills", render: (r) => (r.candidate.verified_badges || []).length ? el("div", { class: "flex gap-1 flex-wrap" }, r.candidate.verified_badges.map((b) => el("span", { class: "hh-badge-verified", text: `✓ ${b.skill_name}` }))) : "—" },
        { label: "Status", render: (r) => el("span", { class: "hh-chip hh-chip-primary", text: r.status_label }) },
        { label: "Applied", render: (r) => formatDate(r.created_at) },
      ],
    })
  );
}

function render() {
  const host = document.getElementById("apps-host");
  if (mode === "kanban") renderKanban(host);
  else renderTable(host);
}

async function load() {
  const { data } = await api.get("/admin/applications/?page_size=100");
  apps = data || [];
  render();
}

(async () => {
  if (!(await initAdminPage())) return;
  document.getElementById("btn-export-csv").addEventListener("click", () => exportFile("csv"));
  document.getElementById("btn-export-xlsx").addEventListener("click", () => exportFile("xlsx"));
  document.getElementById("btn-view-kanban").addEventListener("click", () => { mode = "kanban"; render(); });
  document.getElementById("btn-view-table").addEventListener("click", () => { mode = "table"; render(); });
  load();
})();
