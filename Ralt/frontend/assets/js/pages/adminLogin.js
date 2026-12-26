import { toast } from "../components/toast.js";
import { setButtonLoading } from "../components/ui.js";
import { api } from "../core/api.js";
import { setTokens } from "../core/auth.js";
import { setState } from "../core/store.js";
import { initTheme } from "../core/utils.js";

initTheme();
document.getElementById("admin-login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("admin-login-err");
  const btn = document.getElementById("btn-submit");
  errEl.textContent = "";
  setButtonLoading(btn, true, "Signing in...");
  try {
    const { data } = await api.post(
      "/auth/login/",
      { email: document.getElementById("email").value.trim(), password: document.getElementById("password").value },
      { skipAuth: true }
    );
    if (!["recruiter", "moderator", "super_admin"].includes(data.user.role)) {
      errEl.textContent = "This panel requires a recruiter, moderator, or super admin account.";
      return;
    }
    setTokens(data.tokens);
    setState({ user: data.user, authReady: true });
    toast.success(`Welcome, ${data.user.full_name.split(" ")[0]}!`);
    window.location.href = "/admin/dashboard.html";
  } catch (err) {
    errEl.textContent = err.message;
  } finally {
    setButtonLoading(btn, false);
  }
});
