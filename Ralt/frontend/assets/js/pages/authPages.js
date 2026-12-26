import { toast } from "../components/toast.js";
import { setButtonLoading } from "../components/ui.js";
import { api } from "../core/api.js";
import { setTokens } from "../core/auth.js";
import { setState } from "../core/store.js";
import { getQueryParams } from "../core/utils.js";
import { isValidEmail, isValidIndianPhone, isValidName, validatePassword } from "../core/validators.js";
import { initUserPage } from "./pageShell.js";

function safeNext(fallback) {
  const next = getQueryParams().next;
  if (next && next.startsWith("/") && !next.startsWith("//")) return next;
  return fallback;
}

async function init() {
  await initUserPage();
  const mode = document.body.dataset.authMode;
  const errEl = document.getElementById("auth-error");
  const btn = document.getElementById("auth-submit");

  // Handle email verification link landing on login.html?verify_token=...
  const verifyToken = getQueryParams().verify_token;
  if (mode === "login" && verifyToken) {
    try {
      await api.post("/auth/verify-email/", { token: verifyToken }, { skipAuth: true });
      toast.success("Email verified! You can sign in now.");
    } catch (err) {
      toast.error(err.message);
    }
  }

  if (mode === "login") {
    document.getElementById("login-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      errEl.textContent = "";
      const email = document.getElementById("email").value.trim();
      const password = document.getElementById("password").value;
      if (!isValidEmail(email)) { errEl.textContent = "Enter a valid email address."; return; }
      setButtonLoading(btn, true, "Signing in...");
      try {
        const { data } = await api.post("/auth/login/", { email, password }, { skipAuth: true });
        setTokens(data.tokens);
        setState({ user: data.user, authReady: true });
        toast.success(`Welcome back, ${data.user.full_name.split(" ")[0]}!`);
        const isAdmin = ["recruiter", "moderator", "super_admin"].includes(data.user.role);
        window.location.href = safeNext(isAdmin ? "/admin/dashboard.html" : "/user/jobs.html");
      } catch (err) {
        errEl.textContent = err.message;
      } finally {
        setButtonLoading(btn, false);
      }
    });
  } else if (mode === "register") {
    document.getElementById("register-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      errEl.textContent = "";
      const full_name = document.getElementById("full_name").value.trim();
      const email = document.getElementById("email").value.trim();
      const phone = document.getElementById("phone").value.trim();
      const role = document.getElementById("role").value;
      const password = document.getElementById("password").value;
      if (!isValidName(full_name)) { errEl.textContent = "Enter a valid full name."; return; }
      if (!isValidEmail(email)) { errEl.textContent = "Enter a valid email address."; return; }
      if (!isValidIndianPhone(phone)) { errEl.textContent = "Enter a valid Indian phone (+91XXXXXXXXXX)."; return; }
      const pErr = validatePassword(password);
      if (pErr) { errEl.textContent = pErr; return; }
      setButtonLoading(btn, true, "Creating account...");
      try {
        const { data } = await api.post("/auth/register/", { full_name, email, phone, role, password }, { skipAuth: true });
        setTokens(data.tokens);
        setState({ user: data.user, authReady: true });
        toast.success("Account created! Verification email sent.");
        window.location.href = role === "recruiter" ? "/admin/dashboard.html" : "/user/profile.html";
      } catch (err) {
        errEl.textContent = err.message;
      } finally {
        setButtonLoading(btn, false);
      }
    });
  } else if (mode === "forgot") {
    document.getElementById("forgot-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      errEl.textContent = "";
      const email = document.getElementById("email").value.trim();
      if (!isValidEmail(email)) { errEl.textContent = "Enter a valid email address."; return; }
      setButtonLoading(btn, true, "Sending...");
      try {
        await api.post("/auth/forgot-password/", { email }, { skipAuth: true });
        toast.success("If an account exists, a reset link has been sent.");
      } catch (err) {
        errEl.textContent = err.message;
      } finally {
        setButtonLoading(btn, false);
      }
    });
  } else if (mode === "reset") {
    const token = getQueryParams().token;
    document.getElementById("reset-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      errEl.textContent = "";
      const new_password = document.getElementById("new_password").value;
      const pErr = validatePassword(new_password);
      if (pErr) { errEl.textContent = pErr; return; }
      setButtonLoading(btn, true, "Updating...");
      try {
        await api.post("/auth/reset-password/", { token, new_password }, { skipAuth: true });
        toast.success("Password updated! Please sign in.");
        window.location.href = "/user/login.html";
      } catch (err) {
        errEl.textContent = err.message;
      } finally {
        setButtonLoading(btn, false);
      }
    });
  }
}

init();
