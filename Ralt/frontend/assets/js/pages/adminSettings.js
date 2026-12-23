import { toast } from "../components/toast.js";
import { api } from "../core/api.js";
import { el } from "../core/utils.js";
import { initAdminPage } from "./adminShell.js";

(async () => {
  if (!(await initAdminPage(["super_admin"]))) return;
  const form = document.getElementById("settings-form");
  const { data } = await api.get("/admin/settings/");
  const inputs = {};
  form.replaceChildren(
    ...data.map((s) => {
      const inp = el("input", { class: "hh-input", value: s.value });
      inputs[s.key] = inp;
      return el("div", { class: "hh-field" }, [
        el("label", { class: "hh-label", text: `${s.key} (${s.value_type})` }),
        el("div", { class: "text-xs text-muted", text: s.description }),
        inp,
      ]);
    }),
    el("button", { type: "submit", class: "hh-btn hh-btn-primary", text: "Save Settings" })
  );
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const payload = {};
    for (const [k, inp] of Object.entries(inputs)) payload[k] = inp.value;
    try {
      await api.patch("/admin/settings/", payload);
      toast.success("Site settings saved!");
    } catch (err) { toast.error(err.message); }
  });
})();
