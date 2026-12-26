/**
 * Client-side validators mirroring RALT Hiring backend rules for instant UX feedback.
 * (Server always enforces authoritative validation.)
 */
const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[^\s@]{2,}$/;
const PHONE_RE = /^(\+91)?[6-9]\d{9}$/;
const NAME_RE = /^[A-Za-z][A-Za-z\s.'-]{1,119}$/;

export function isValidEmail(val) {
  return EMAIL_RE.test(String(val || "").trim());
}

export function isValidIndianPhone(val) {
  const cleaned = String(val || "").replace(/[\s-]/g, "");
  if (!cleaned) return true;
  return PHONE_RE.test(cleaned);
}

export function isValidName(val) {
  return NAME_RE.test(String(val || "").trim().replace(/\s+/g, " "));
}

export function validatePassword(val) {
  const p = String(val || "");
  if (p.length < 8) return "Password must be at least 8 characters.";
  if (!/[A-Za-z]/.test(p) || !/\d/.test(p)) return "Password must include at least one letter and one number.";
  return null;
}

export function isValidHttpUrl(val) {
  const s = String(val || "").trim();
  if (!s) return true;
  try {
    const parsed = new URL(s);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}

export function isValidLinkedInUrl(val) {
  const s = String(val || "").trim();
  if (!s) return true;
  if (!isValidHttpUrl(s)) return false;
  const host = new URL(s).hostname.toLowerCase();
  return host === "linkedin.com" || host === "www.linkedin.com" || host === "in.linkedin.com";
}

export function validateResumeFile(file, maxMb = 5) {
  if (!file) return "Select a PDF or DOCX file.";
  const ext = file.name.slice(file.name.lastIndexOf(".")).toLowerCase();
  if (ext !== ".pdf" && ext !== ".docx") return "Only .pdf and .docx resumes are allowed.";
  if (file.size > maxMb * 1024 * 1024) return `File exceeds ${maxMb} MB limit.`;
  return null;
}

export function validateRange(minVal, maxVal, label = "Range") {
  if (minVal !== "" && maxVal !== "" && minVal !== null && maxVal !== null) {
    if (Number(maxVal) < Number(minVal)) return `${label} maximum must be >= minimum.`;
  }
  return null;
}

export function validateFutureDate(dateStr) {
  if (!dateStr) return null;
  if (new Date(dateStr).getTime() <= Date.now()) return "Expiry date must be in the future.";
  return null;
}
