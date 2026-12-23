import { openModal } from "../components/modal.js";
import { createEmptyState, createErrorState } from "../components/ui.js";
import { api } from "../core/api.js";
import { el, formatDate } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

async function openArticle(slug) {
  try {
    const { data: a } = await api.get(`/articles/${encodeURIComponent(slug)}/`, { skipAuth: true });
    const text = String(a.body || "").replace(/<\/p>/gi, "\n\n").replace(/<[^>]*>/g, "");
    openModal({
      title: a.title,
      maxWidth: "680px",
      body: el("div", {}, [
        el("div", { class: "text-xs text-muted mb-4", text: `${a.category} · ${a.read_time_minutes} min read · ${formatDate(a.published_at)}` }),
        el("p", { style: "white-space:pre-line;line-height:1.75;", text }),
      ]),
    });
  } catch (err) {
    console.error(err);
  }
}

async function init() {
  await initUserPage();
  const host = document.getElementById("articles-grid");
  try {
    const { data } = await api.get("/articles/?page_size=24", { skipAuth: true });
    if (!data.length) {
      host.append(createEmptyState({ title: "No articles published yet", message: "Check back soon." }));
      return;
    }
    data.forEach((a) => {
      host.append(
        el("article", { class: "hh-job-card" }, [
          el("span", { class: "hh-chip hh-chip-primary", style: "width:fit-content;", text: a.category }),
          el("h3", { text: a.title }),
          el("p", { class: "text-sm text-muted", text: a.excerpt }),
          el("div", { class: "hh-job-footer" }, [
            el("span", { class: "text-xs text-muted", text: `${a.read_time_minutes} min read` }),
            el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-soft", text: "Read Article", onClick: () => openArticle(a.slug) }),
          ]),
        ])
      );
    });
  } catch (err) {
    host.replaceChildren(createErrorState({ message: err.message, onRetry: init }));
  }
}

init();
