import { toast } from "../components/toast.js";
import { createEmptyState } from "../components/ui.js";
import { api } from "../core/api.js";
import { requireAuth } from "../core/guards.js";
import { setState } from "../core/store.js";
import { clearChildren, el, timeAgo } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

async function load() {
  const host = document.getElementById("notif-list");
  const { data } = await api.get("/notifications/?page_size=30");
  const unread = await api.get("/notifications/unread-count/");
  setState({ unreadCount: unread.data.unread_count || 0 });
  clearChildren(host);
  if (!data.length) {
    host.append(createEmptyState({ title: "All caught up!", message: "No notifications yet." }));
    return;
  }
  data.forEach((n) => {
    host.append(
      el("div", {
        class: "hh-card flex justify-between items-start gap-3",
        style: `padding:14px 18px;border-left:${n.is_read ? "1px solid var(--hh-border)" : "4px solid var(--hh-primary)"};`,
      }, [
        el("div", {}, [
          el("div", { class: n.is_read ? "text-sm fw-600" : "text-sm fw-700", text: n.title }),
          el("div", { class: "text-sm text-muted", text: n.body }),
          el("div", { class: "text-xs text-muted mt-1", text: timeAgo(n.created_at) }),
        ]),
        !n.is_read
          ? el("button", { type: "button", class: "hh-btn hh-btn-sm hh-btn-soft", text: "Mark read", onClick: async () => { await api.post(`/notifications/${n.id}/read/`); load(); } })
          : null,
      ])
    );
  });
}

(async () => {
  await initUserPage();
  if (!(await requireAuth())) return;
  document.getElementById("btn-read-all").addEventListener("click", async () => {
    await api.post("/notifications/read-all/");
    toast.success("All notifications marked read.");
    load();
  });
  load();
})();
