import { toast } from "../components/toast.js";
import { setButtonLoading } from "../components/ui.js";
import { api, getMastersCached } from "../core/api.js";
import { el, getQueryParams } from "../core/utils.js";
import { validateRange } from "../core/validators.js";
import { initAdminPage } from "./adminShell.js";

function fillSelect(id, rows, labelFn) {
  const sel = document.getElementById(id);
  sel.replaceChildren(...rows.map((r) => el("option", { value: String(r.id), text: labelFn(r) })));
}

(async () => {
  const user = await initAdminPage();
  if (!user) return;
  const editId = getQueryParams().id;
  const masters = await getMastersCached();
  const { data: companies } = await api.get("/admin/companies/?page_size=100");

  fillSelect("jf-company", companies, (c) => c.name);
  fillSelect("jf-location", masters.locations || [], (l) => `${l.city}, ${l.state}`);
  fillSelect("jf-industry", masters.industries || [], (i) => i.name);
  fillSelect("jf-department", masters.departments || [], (d) => d.name);

  if (user.role === "recruiter") document.getElementById("company-field-wrap").classList.add("hidden");

  if (editId) {
    document.getElementById("form-heading").textContent = "Edit Job";
    const { data: job } = await api.get(`/admin/jobs/${editId}/`);
    document.getElementById("jf-title").value = job.title;
    document.getElementById("jf-location").value = String(job.location.id);
    document.getElementById("jf-work-mode").value = job.work_mode;
    document.getElementById("jf-job-type").value = job.job_type;
    document.getElementById("jf-exp-level").value = job.experience_level;
    document.getElementById("jf-status").value = job.status === "expired" ? "closed" : job.status;
    document.getElementById("jf-exp-min").value = job.experience_min;
    document.getElementById("jf-exp-max").value = job.experience_max;
    document.getElementById("jf-sal-min").value = job.salary_min_lpa ?? "";
    document.getElementById("jf-sal-max").value = job.salary_max_lpa ?? "";
    document.getElementById("jf-desc").value = String(job.description || "").replace(/<[^>]*>/g, "");
    document.getElementById("jf-req").value = String(job.requirements || "").replace(/<[^>]*>/g, "");
    document.getElementById("jf-ben").value = String(job.benefits || "").replace(/<[^>]*>/g, "");
    document.getElementById("jf-hide-sal").checked = Boolean(job.hide_salary);
    document.getElementById("jf-urgent").checked = Boolean(job.is_urgent);
  }

  document.getElementById("job-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const errEl = document.getElementById("jf-error");
    const btn = document.getElementById("jf-submit");
    errEl.textContent = "";
    const expMin = Number(document.getElementById("jf-exp-min").value);
    const expMax = Number(document.getElementById("jf-exp-max").value);
    const salMin = document.getElementById("jf-sal-min").value;
    const salMax = document.getElementById("jf-sal-max").value;
    const rangeErr = validateRange(expMin, expMax, "Experience") || validateRange(salMin, salMax, "Salary");
    if (rangeErr) { errEl.textContent = rangeErr; return; }

    const payload = {
      title: document.getElementById("jf-title").value.trim(),
      location_id: Number(document.getElementById("jf-location").value),
      industry_id: Number(document.getElementById("jf-industry").value),
      department_id: Number(document.getElementById("jf-department").value),
      work_mode: document.getElementById("jf-work-mode").value,
      job_type: document.getElementById("jf-job-type").value,
      experience_level: document.getElementById("jf-exp-level").value,
      experience_min: expMin,
      experience_max: expMax,
      salary_min_lpa: salMin ? Number(salMin) : null,
      salary_max_lpa: salMax ? Number(salMax) : null,
      hide_salary: document.getElementById("jf-hide-sal").checked,
      is_urgent: document.getElementById("jf-urgent").checked,
      status: document.getElementById("jf-status").value,
      description: document.getElementById("jf-desc").value.trim(),
      requirements: document.getElementById("jf-req").value.trim(),
      benefits: document.getElementById("jf-ben").value.trim(),
    };
    if (!editId && user.role !== "recruiter") {
      payload.company_id = Number(document.getElementById("jf-company").value);
    }

    setButtonLoading(btn, true, "Saving...");
    try {
      if (editId) await api.patch(`/admin/jobs/${editId}/`, payload);
      else await api.post("/admin/jobs/", payload);
      toast.success(editId ? "Job updated!" : "Job created!");
      window.location.href = "/admin/jobs.html";
    } catch (err) {
      errEl.textContent = err.message;
    } finally {
      setButtonLoading(btn, false);
    }
  });
})();
