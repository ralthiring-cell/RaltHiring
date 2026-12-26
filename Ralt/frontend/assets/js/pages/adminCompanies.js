import { createDataTable } from "../components/dataTable.js";
import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { el } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

let isStaff = false;

async function load() {
  const { data: comps } = await api.get("/admin/companies/?page_size=50");
  document.getElementById("companies-host").replaceChildren(
    createDataTable({
      rows: comps,
      columns: [
        { label: "Name", render: (r) => r.name },
        { label: "Industry", render: (r) => r.industry.name },
        { label: "Size", render: (r) => r.company_size },
        { label: "Jobs", render: (r) => String(r.active_jobs_count) },
        { label: "Rating", render: (r) => `★ ${r.avg_rating} (${r.reviews_count})` },
        {
          label: "Verified",
          render: (r) => isStaff
            ? el("button", {
                type: "button", class: `hh-btn hh-btn-sm ${r.is_verified ? "hh-btn-soft" : "hh-btn-outline"}`,
                text: r.is_verified ? "✓ Verified" : "Verify",
                onClick: async () => { await api.patch(`/admin/companies/${r.id}/`, { is_verified: !r.is_verified }); toast.success("Updated verification."); load(); },
              })
            : el("span", { class: "hh-chip", text: r.is_verified ? "Verified" : "Unverified" }),
        },
      ],
    })
  );

  if (isStaff) {
    document.getElementById("reviews-section").classList.remove("hidden");
    const { data: revs } = await api.get("/admin/reviews/?status=pending");
    document.getElementById("reviews-host").replaceChildren(
      createDataTable({
        rows: revs,
        emptyText: "No pending reviews.",
        columns: [
          { label: "Title", render: (r) => r.title },
          { label: "Rating", render: (r) => `★ ${r.rating}` },
          { label: "Author", render: (r) => r.author_name },
          {
            label: "Moderate",
            render: (r) => el("div", { class: "flex gap-1" }, [
              el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-primary", text: "Approve", onClick: async () => { await api.post(`/admin/reviews/${r.id}/moderate/`, { decision: "approve" }); toast.success("Approved."); load(); } }),
              el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Reject", onClick: async () => { await api.post(`/admin/reviews/${r.id}/moderate/`, { decision: "reject" }); toast.info("Rejected."); load(); } }),
            ]),
          },
        ],
      })
    );
  }
}

(async () => {
  const user = await initAdminPage();
  if (!user) return;
  isStaff = ["moderator", "super_admin"].includes(user.role);
  load();
})();
