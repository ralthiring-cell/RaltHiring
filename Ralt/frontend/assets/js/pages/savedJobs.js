import { openApplyModal } from "../components/applyModal.js";
import { createJobCard } from "../components/jobCard.js";
import { toast } from "../components/toast.js";
import { createEmptyState } from "../components/ui.js";
import { api } from "../core/api.js";
import { requireAuth } from "../core/guards.js";
import { clearChildren } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

async function load() {
  const host = document.getElementById("saved-list");
  const { data } = await api.get("/jobs/saved/?page_size=24");
  clearChildren(host);
  if (!data.length) {
    host.append(createEmptyState({ title: "No saved jobs", message: "Bookmark roles to review and apply later.", actionLabel: "Browse Jobs", onAction: () => { window.location.href = "/user/jobs.html"; } }));
    return;
  }
  data.forEach((job) => {
    host.append(
      createJobCard(job, {
        onToggleSave: async (j) => {
          await api.post(`/jobs/${encodeURIComponent(j.slug)}/save/`);
          toast.info("Removed from saved jobs.");
          load();
        },
        onApply: (j, btn) => openApplyModal(j, { onApplied: () => { btn.disabled = true; btn.textContent = "Applied ✓"; } }),
      })
    );
  });
}

(async () => {
  await initUserPage();
  if (!(await requireAuth())) return;
  load();
})();
