import { toast } from "../components/toast.js";
import { createEmptyState } from "../components/ui.js";
import { api } from "../core/api.js";
import { requireRole } from "../core/guards.js";
import { clearChildren, el } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

async function load() {
  const host = document.getElementById("alerts-list");
  const { data } = await api.get("/alerts/");
  clearChildren(host);
  if (!data.length) {
    host.append(createEmptyState({ title: "No job alerts yet", message: "Create an alert above to get notified when matching jobs go live." }));
    return;
  }
  data.forEach((a) => {
    host.append(
      el("div", { class: "hh-card flex justify-between items-center flex-wrap gap-3", style: "padding:16px 20px;" }, [
        el("div", {}, [
          el("strong", { text: a.name }),
          el("div", { class: "text-xs text-muted mt-1", text: `Keyword: ${a.keywords || "Any"} · Frequency: ${a.frequency} · ${a.is_active ? "Active" : "Paused"}` }),
        ]),
        el("div", { class: "flex gap-2" }, [
          el("button", {
            type: "button", class: "hh-btn hh-btn-sm hh-btn-outline", text: a.is_active ? "Pause" : "Resume",
            onClick: async () => { await api.patch(`/alerts/${a.id}/`, { is_active: !a.is_active }); load(); },
          }),
          el("button", {
            type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Delete",
            onClick: async () => { await api.delete(`/alerts/${a.id}/`); toast.info("Alert deleted."); load(); },
          }),
        ]),
      ])
    );
  });
}

(async () => {
  await initUserPage();
  if (!(await requireRole(["job_seeker"]))) return;
  document.getElementById("alert-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await api.post("/alerts/", {
        name: document.getElementById("a-name").value.trim(),
        keywords: document.getElementById("a-kw").value.trim(),
        frequency: document.getElementById("a-freq").value,
      });
      e.target.reset();
      toast.success("Job alert created!");
      load();
    } catch (err) { toast.error(err.message); }
  });
  load();
})();
