import { createDataTable } from "../components/dataTable.js";
import { openModal } from "../components/modal.js";
import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { el, formatDate } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

function openArticleForm() {
  const title = el("input", { class: "hh-input", placeholder: "Article title" });
  const cat = el("input", { class: "hh-input", value: "Career Advice" });
  const excerpt = el("input", { class: "hh-input", placeholder: "Short summary" });
  const body = el("textarea", { class: "hh-textarea", rows: "5", placeholder: "Article body..." });
  const status = el("select", { class: "hh-select" }, ["draft", "published"].map((s) => el("option", { value: s, text: s })));
  const save = el("button", { type: "button", class: "hh-btn hh-btn-primary", text: "Save Article" });
  const modal = openModal({
    title: "New Career Article",
    body: el("div", {}, [
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Title" }), title]),
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Category" }), cat]),
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Excerpt" }), excerpt]),
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Body" }), body]),
      el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: "Status" }), status]),
    ]),
    footer: [el("button", { type: "button", class: "hh-btn hh-btn-outline", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    try {
      await api.post("/admin/articles/", { title: title.value.trim(), category: cat.value.trim(), excerpt: excerpt.value.trim(), body: body.value.trim(), status: status.value });
      toast.success("Article created.");
      modal.close();
      load();
    } catch (err) { toast.error(err.message); }
  });
}

async function load() {
  const { data } = await api.get("/admin/articles/?page_size=50");
  document.getElementById("articles-host").replaceChildren(
    createDataTable({
      rows: data,
      columns: [
        { label: "Title", key: "title" },
        { label: "Category", key: "category" },
        { label: "Views", key: "views_count" },
        { label: "Published", render: (r) => formatDate(r.published_at) },
        {
          label: "Delete",
          render: (r) => el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-danger", text: "Delete", onClick: async () => { await api.delete(`/admin/articles/${r.id}/`); toast.info("Deleted."); load(); } }),
        },
      ],
    })
  );
}

(async () => {
  if (!(await initAdminPage(["moderator", "super_admin"]))) return;
  document.getElementById("btn-new-art").addEventListener("click", openArticleForm);
  load();
})();
