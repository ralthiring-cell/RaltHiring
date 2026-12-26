/**
 * KPI StatCard component for the Admin / Recruiter Dashboard.
 */
import { el } from "../core/utils.js";

export function createStatCard({ label, value, subtext = "", accent = "var(--hh-primary)" }) {
  return el("div", { class: "hh-stat-card", style: `border-top:3px solid ${accent};` }, [
    el("div", { class: "text-xs fw-600 text-muted", style: "text-transform:uppercase;letter-spacing:0.04em;", text: label }),
    el("div", { class: "hh-stat-value", text: String(value ?? 0) }),
    subtext ? el("div", { class: "text-xs text-muted mt-2", text: subtext }) : null,
  ]);
}
