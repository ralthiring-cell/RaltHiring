/**
 * Complete Naukri-style 13-section Profile Page wired live to /api/v1/profiles/me/:
 * Hero Ring | Quick Links | Resume | Headline | Key Skills | Employment | Education
 * IT Skills | Projects | Profile Summary | Accomplishments | Career Profile
 * Personal Details + Languages | Diversity & Inclusion
 */
import { confirmDialog, openModal } from "../components/modal.js";
import { createCompletionRing } from "../components/navbar.js";
import { toast } from "../components/toast.js";
import { setButtonLoading } from "../components/ui.js";
import { api, getMastersCached } from "../core/api.js";
import { API_ORIGIN } from "../core/config.js";
import { requireRole } from "../core/guards.js";
import { el, formatDate } from "../core/utils.js";
import { validateResumeFile } from "../core/validators.js";
import { initUserPage } from "./pageShell.js";

let masters = null;
let profile = null;

async function reload() {
  const { data } = await api.get("/profiles/me/");
  profile = data;
  render();
}

async function patchJsonSection(field, value, msg = "Saved!") {
  try {
    await api.patch("/profiles/me/", { [field]: value });
    toast.success(msg);
    await reload();
  } catch (err) {
    toast.error(err.message);
  }
}

function fieldBox(label, control) {
  return el("div", { class: "hh-field" }, [el("label", { class: "hh-label", text: label }), control]);
}

function pencilBtn(ariaLabel, onClick) {
  return el("button", {
    type: "button",
    class: "hh-icon-btn",
    style: "width:30px;height:30px;font-size:0.8rem;",
    "aria-label": ariaLabel,
    text: "✎",
    onClick,
  });
}

function addLink(label, onClick) {
  return el("button", {
    type: "button",
    class: "text-sm fw-600",
    style: "border:0;background:none;color:var(--nh-blue);cursor:pointer;padding:0;",
    text: label,
    onClick,
  });
}

function infoPair(label, val) {
  return el("div", {}, [
    el("div", { class: "text-xs text-muted", text: label }),
    el("div", { class: "text-sm fw-600 mt-1", style: "color:var(--nh-ink);", text: val || "Add details" }),
  ]);
}

// ---------- Modals ----------

function openEditBasicModal() {
  const headline = el("input", { class: "hh-input", value: profile.headline || "" });
  const locSel = el("select", { class: "hh-select" }, [
    el("option", { value: "", text: "Select location..." }),
    ...(masters.locations || []).map((l) => el("option", { value: String(l.id), selected: profile.location?.id === l.id, text: `${l.city}, ${l.state}` })),
  ]);
  const expIn = el("input", { class: "hh-input", type: "number", step: "0.5", value: profile.total_experience_years || "0" });
  const curCtc = el("input", { class: "hh-input", type: "number", step: "0.5", value: profile.current_ctc_lpa || "" });
  const expCtc = el("input", { class: "hh-input", type: "number", step: "0.5", value: profile.expected_ctc_lpa || "" });
  const notice = el("select", { class: "hh-select" }, [
    ["immediate", "Immediate"], ["15_days", "15 Days"], ["30_days", "1 Month notice period"], ["60_days", "2 Months notice period"], ["90_days", "3 Months notice period"], ["serving", "Serving Notice"],
  ].map(([v, l]) => el("option", { value: v, selected: profile.notice_period === v, text: l })));
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: "Edit Basic Details",
    body: el("div", {}, [
      fieldBox("Headline", headline),
      fieldBox("Location", locSel),
      el("div", { class: "hh-kpi-grid" }, [
        fieldBox("Total Experience (Years)", expIn),
        fieldBox("Notice Period", notice),
        fieldBox("Current CTC (LPA)", curCtc),
        fieldBox("Expected CTC (LPA)", expCtc),
      ]),
    ]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    setButtonLoading(save, true);
    try {
      await api.patch("/profiles/me/", {
        headline: headline.value.trim(),
        location_id: locSel.value ? Number(locSel.value) : null,
        total_experience_years: Number(expIn.value || 0),
        current_ctc_lpa: curCtc.value ? Number(curCtc.value) : null,
        expected_ctc_lpa: expCtc.value ? Number(expCtc.value) : null,
        notice_period: notice.value,
      });
      toast.success("Profile updated!");
      modal.close();
      reload();
    } catch (err) { toast.error(err.message); } finally { setButtonLoading(save, false); }
  });
}

function openEditSummaryModal() {
  const txt = el("textarea", { class: "hh-textarea", rows: "6" }, String(profile.summary || "").replace(/<[^>]*>/g, ""));
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: "Edit Profile Summary",
    body: txt,
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    await api.patch("/profiles/me/", { summary: txt.value.trim() });
    toast.success("Summary saved.");
    modal.close();
    reload();
  });
}

function openAddSkillModal() {
  const sel = el("select", { class: "hh-select" }, (masters.skills || []).map((s) => el("option", { value: String(s.id), text: s.name })));
  const prof = el("select", { class: "hh-select" }, ["beginner", "intermediate", "advanced", "expert"].map((p) => el("option", { value: p, text: p })));
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Add Skill" });
  const modal = openModal({
    title: "Add Key Skill",
    body: el("div", {}, [fieldBox("Skill", sel), fieldBox("Proficiency", prof)]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    await api.post("/profiles/me/skills/", { skill_id: Number(sel.value), proficiency: prof.value });
    toast.success("Skill added!");
    modal.close();
    reload();
  });
}

function openAddEmploymentModal() {
  const company = el("input", { class: "hh-input", placeholder: "Company name" });
  const title = el("input", { class: "hh-input", placeholder: "Job title" });
  const start = el("input", { class: "hh-input", type: "date" });
  const end = el("input", { class: "hh-input", type: "date" });
  const curr = el("input", { type: "checkbox", checked: true });
  const desc = el("textarea", { class: "hh-textarea", rows: "4", placeholder: "Key responsibilities and impact..." });
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: "Add Employment",
    body: el("div", {}, [
      fieldBox("Company *", company),
      fieldBox("Job Title *", title),
      el("div", { class: "hh-kpi-grid" }, [fieldBox("Start Date *", start), fieldBox("End Date", end)]),
      el("label", { class: "flex items-center gap-2 text-sm mb-3" }, [curr, "Currently working here"]),
      fieldBox("Job Description", desc),
    ]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    try {
      await api.post("/profiles/me/experience/", {
        company_name: company.value.trim(),
        job_title: title.value.trim(),
        start_date: start.value,
        end_date: curr.checked ? null : (end.value || null),
        is_current: curr.checked,
        description: desc.value.trim(),
      });
      toast.success("Employment added!");
      modal.close();
      reload();
    } catch (err) { toast.error(err.message); }
  });
}

function openAddEducationModal() {
  const lvl = el("select", { class: "hh-select" }, (masters.education_levels || []).map((e) => el("option", { value: String(e.id), text: e.name })));
  const inst = el("input", { class: "hh-input", placeholder: "University / Institute" });
  const field = el("input", { class: "hh-input", placeholder: "Specialization (e.g., Computer Science)" });
  const sy = el("input", { class: "hh-input", type: "number", value: "2019" });
  const ey = el("input", { class: "hh-input", type: "number", value: "2023" });
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: "Add Education",
    body: el("div", {}, [
      fieldBox("Qualification", lvl),
      fieldBox("Institution *", inst),
      fieldBox("Field of Study", field),
      el("div", { class: "hh-kpi-grid" }, [fieldBox("Start Year", sy), fieldBox("End Year", ey)]),
    ]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    try {
      await api.post("/profiles/me/education/", { education_level_id: Number(lvl.value), institution: inst.value.trim(), field_of_study: field.value.trim(), start_year: Number(sy.value), end_year: Number(ey.value) });
      toast.success("Education added!");
      modal.close();
      reload();
    } catch (err) { toast.error(err.message); }
  });
}

function openItSkillModal(existing = null, index = -1) {
  const skill = el("input", { class: "hh-input", value: existing?.skill || "", placeholder: "e.g., Python, Docker, FastAPI" });
  const version = el("input", { class: "hh-input", value: existing?.version || "", placeholder: "e.g., 3.12" });
  const lastUsed = el("input", { class: "hh-input", value: existing?.last_used || "2026", placeholder: "e.g., 2026" });
  const exp = el("input", { class: "hh-input", value: existing?.experience || "", placeholder: "e.g., 4 Years 0 Month" });
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: existing ? "Edit IT Skill" : "Add IT Skill",
    body: el("div", {}, [
      fieldBox("Skill / Software *", skill),
      el("div", { class: "hh-kpi-grid" }, [fieldBox("Version", version), fieldBox("Last Used Year", lastUsed)]),
      fieldBox("Experience", exp),
    ]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    if (!skill.value.trim()) { toast.error("Skill name is required."); return; }
    const list = [...(profile.it_skills || [])];
    const entry = { skill: skill.value.trim(), version: version.value.trim() || "-", last_used: lastUsed.value.trim() || "-", experience: exp.value.trim() || "-" };
    if (index >= 0) list[index] = entry;
    else list.push(entry);
    modal.close();
    await patchJsonSection("it_skills", list, "IT skill saved!");
  });
}

function openProjectModal(existing = null, index = -1) {
  const title = el("input", { class: "hh-input", value: existing?.title || "", placeholder: "Project title" });
  const client = el("input", { class: "hh-input", value: existing?.client || "", placeholder: "Client / Company" });
  const duration = el("input", { class: "hh-input", value: existing?.duration || "", placeholder: "e.g., Nov 2023 to Jun 2024 (Full Time)" });
  const desc = el("textarea", { class: "hh-textarea", rows: "4", placeholder: "Describe what you built and its impact..." }, existing?.description || "");
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: existing ? "Edit Project" : "Add Project",
    body: el("div", {}, [
      fieldBox("Project Title *", title),
      fieldBox("Client / Organization", client),
      fieldBox("Duration & Mode", duration),
      fieldBox("Description", desc),
    ]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    if (!title.value.trim()) { toast.error("Project title required."); return; }
    const list = [...(profile.projects || [])];
    const entry = { title: title.value.trim(), client: client.value.trim(), duration: duration.value.trim(), description: desc.value.trim() };
    if (index >= 0) list[index] = entry;
    else list.push(entry);
    modal.close();
    await patchJsonSection("projects", list, "Project saved!");
  });
}

function openAccomplishmentModal(bucketKey, bucketLabel) {
  const title = el("input", { class: "hh-input", placeholder: `${bucketLabel} title / name` });
  const url = el("input", { class: "hh-input", placeholder: "https://..." });
  const issuer = el("input", { class: "hh-input", placeholder: "Issuer / Organization / Validity (optional)" });
  const desc = el("textarea", { class: "hh-textarea", rows: "3", placeholder: "Short description (optional)" });
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: `Add ${bucketLabel}`,
    body: el("div", {}, [fieldBox("Title *", title), fieldBox("URL / Link", url), fieldBox("Issuer / Validity", issuer), fieldBox("Description", desc)]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    if (!title.value.trim()) { toast.error("Title is required."); return; }
    const acc = { ...(profile.accomplishments || {}) };
    const arr = [...(acc[bucketKey] || [])];
    arr.push({ title: title.value.trim(), url: url.value.trim(), issuer: issuer.value.trim(), description: desc.value.trim() });
    acc[bucketKey] = arr;
    modal.close();
    await patchJsonSection("accomplishments", acc, `${bucketLabel} added!`);
  });
}

function openCareerProfileModal() {
  const cp = profile.career_profile || {};
  const fields = [
    ["current_industry", "Current industry"],
    ["department", "Department"],
    ["role_category", "Role category"],
    ["job_role", "Job role"],
    ["desired_job_type", "Desired job type"],
    ["desired_employment_type", "Desired employment type"],
    ["preferred_job_role", "Preferred job role"],
    ["preferred_locations", "Preferred work location"],
    ["preferred_salary", "Preferred annual salary"],
    ["preferred_shift", "Preferred shift"],
  ];
  const inputs = {};
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: "Edit Career Profile",
    maxWidth: "660px",
    body: el("div", { class: "hh-kpi-grid" }, fields.map(([k, lbl]) => {
      inputs[k] = el("input", { class: "hh-input", value: cp[k] || "" });
      return fieldBox(lbl, inputs[k]);
    })),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    const out = {};
    fields.forEach(([k]) => { out[k] = inputs[k].value.trim(); });
    modal.close();
    await patchJsonSection("career_profile", out, "Career profile saved!");
  });
}

function openPersonalDetailsModal() {
  const pd = profile.personal_details || {};
  const fields = [
    ["gender_marital", "Gender & Marital status"],
    ["dob", "Date of birth"],
    ["work_permit", "Work permit"],
    ["address", "Address"],
    ["category", "Category"],
  ];
  const inputs = {};
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: "Edit Personal Details",
    body: el("div", { class: "hh-kpi-grid" }, fields.map(([k, lbl]) => {
      inputs[k] = el("input", { class: "hh-input", value: pd[k] || "" });
      return fieldBox(lbl, inputs[k]);
    })),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    const out = {};
    fields.forEach(([k]) => { out[k] = inputs[k].value.trim(); });
    modal.close();
    await patchJsonSection("personal_details", out, "Personal details saved!");
  });
}

function openAddLanguageModal() {
  const name = el("input", { class: "hh-input", placeholder: "e.g., English, Hindi, Marathi" });
  const prof = el("select", { class: "hh-select" }, ["Beginner", "Proficient", "Expert"].map((p) => el("option", { value: p, text: p })));
  const r = el("input", { type: "checkbox", checked: true });
  const w = el("input", { type: "checkbox", checked: true });
  const s = el("input", { type: "checkbox", checked: true });
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: "Add Language",
    body: el("div", {}, [
      fieldBox("Language *", name),
      fieldBox("Proficiency", prof),
      el("div", { class: "flex gap-4 mt-2 text-sm" }, [
        el("label", { class: "flex items-center gap-1" }, [r, "Read"]),
        el("label", { class: "flex items-center gap-1" }, [w, "Write"]),
        el("label", { class: "flex items-center gap-1" }, [s, "Speak"]),
      ]),
    ]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    if (!name.value.trim()) return;
    const langs = [...(profile.languages || [])];
    langs.push({ language: name.value.trim(), proficiency: prof.value, read: r.checked, write: w.checked, speak: s.checked });
    modal.close();
    await patchJsonSection("languages", langs, "Language added!");
  });
}

function openDiversityModal() {
  const di = profile.diversity_info || {};
  const dis = el("input", { class: "hh-input", value: di.disability || "", placeholder: "e.g., Do not have disability" });
  const mil = el("input", { class: "hh-input", value: di.military || "", placeholder: "e.g., Never served" });
  const brk = el("input", { class: "hh-input", value: di.career_break || "", placeholder: "e.g., Have not taken" });
  const save = el("button", { type: "button", class: "nh-blue-pill", text: "Save" });
  const modal = openModal({
    title: "Diversity & Inclusion",
    body: el("div", {}, [fieldBox("Disability status", dis), fieldBox("Military experience", mil), fieldBox("Career break", brk)]),
    footer: [el("button", { type: "button", class: "nh-outline-pill", text: "Cancel", onClick: () => modal.close() }), save],
  });
  save.addEventListener("click", async () => {
    modal.close();
    await patchJsonSection("diversity_info", { disability: dis.value.trim(), military: mil.value.trim(), career_break: brk.value.trim() }, "Saved!");
  });
}

// ---------- Main Render ----------

const ACCOMPLISHMENT_BUCKETS = [
  ["online_profiles", "Online profile", "Add link to online professional profiles (e.g., LinkedIn, GitHub)"],
  ["work_samples", "Work sample", "Link relevant work samples (e.g., GitHub, portfolio)"],
  ["publications", "White paper / Research publication / Journal entry", "Add links to your online publications"],
  ["presentations", "Presentation", "Add links to your online presentations"],
  ["patents", "Patent", "Add details of patents you have filed"],
  ["certifications", "Certification", "Add details of certifications you have completed"],
];

function render() {
  const root = document.getElementById("profile-root");
  const defaultResume = (profile.resumes || []).find((r) => r.is_default) || (profile.resumes || [])[0];
  const filePicker = el("input", { type: "file", accept: ".pdf,.docx", class: "hidden" });

  async function handleResumeFile(file) {
    const err = validateResumeFile(file);
    if (err) { toast.error(err); return; }
    const fd = new FormData();
    fd.append("file", file);
    fd.append("title", file.name.replace(/\.[^.]+$/, ""));
    fd.append("is_default", "true");
    try {
      await api.upload("/profiles/me/resumes/", fd);
      toast.success("Resume updated securely!");
      reload();
    } catch (e) { toast.error(e.message); }
  }
  filePicker.addEventListener("change", () => filePicker.files?.[0] && handleResumeFile(filePicker.files[0]));

  const dropBox = el("div", {
    class: "nh-dashed-drop mt-3",
    onDragover: (e) => { e.preventDefault(); dropBox.classList.add("drag-over"); },
    onDragleave: () => dropBox.classList.remove("drag-over"),
    onDrop: (e) => { e.preventDefault(); dropBox.classList.remove("drag-over"); const f = e.dataTransfer?.files?.[0]; if (f) handleResumeFile(f); },
  }, [
    filePicker,
    el("button", { type: "button", class: "nh-outline-pill", text: "Update resume", onClick: () => filePicker.click() }),
    el("div", { class: "text-xs text-muted", text: "Supported Formats: pdf, docx, upto 5 MB" }),
  ]);

  const noticeLabel = { immediate: "Immediate", "15_days": "15 Days", "30_days": "1 Month notice period", "60_days": "2 Months notice period", "90_days": "3 Months notice period" }[profile.notice_period] || profile.notice_period;
  const itSkills = profile.it_skills || [];
  const projects = profile.projects || [];
  const acc = profile.accomplishments || {};
  const cp = profile.career_profile || {};
  const pd = profile.personal_details || {};
  const langs = profile.languages || [];
  const di = profile.diversity_info || {};

  root.replaceChildren(
    // 1. Hero Card
    el("section", { class: "nh-profile-hero" }, [
      createCompletionRing(profile.profile_completion_pct || 0, profile.full_name, 118, "2.1rem"),
      el("div", { style: "flex:1;min-width:260px;" }, [
        el("div", { class: "flex justify-between items-start flex-wrap gap-2" }, [
          el("div", {}, [
            el("div", { class: "flex items-center gap-2" }, [
              el("h1", { style: "font-size:1.55rem;", text: profile.full_name }),
              pencilBtn("Edit profile", openEditBasicModal),
            ]),
            el("div", { class: "fw-600 text-sm mt-1", style: "color:var(--nh-sub);", text: profile.headline || "Add a professional headline" }),
          ]),
          el("span", { class: "text-xs text-muted", text: `Profile last updated — ${formatDate(profile.updated_at)}` }),
        ]),
        el("div", { class: "nh-profile-meta-grid" }, [
          el("span", { text: `📍 ${profile.location ? `${profile.location.city}, ${profile.location.state}` : "Add location"}` }),
          el("span", { text: `📞 ${profile.phone || "Add phone"}` }),
          el("span", { text: `💼 ${profile.total_experience_years || 0} Years` }),
          el("span", { text: `✉️ ${profile.email} ✓` }),
          el("span", { text: `₹ ${profile.expected_ctc_lpa ? `${profile.expected_ctc_lpa} LPA expected` : "Add expected CTC"}` }),
          el("span", { text: `📅 ${noticeLabel}` }),
        ]),
      ]),
    ]),

    // 2. Body: Sticky Quick Links + Stacked 12 Sections
    el("div", { class: "nh-profile-body" }, [
      el("aside", { class: "nh-card nh-sticky-col", style: "padding:18px 20px;" }, [
        el("h2", { style: "font-size:1.05rem;margin-bottom:6px;", text: "Quick links" }),
        el("div", { class: "nh-quick-row" }, [el("a", { href: "#sec-resume", text: "Resume" }), el("a", { href: "#sec-resume", class: "action", text: "Update", onClick: (e) => { e.preventDefault(); filePicker.click(); } })]),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-headline", text: "Resume headline" })),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-skills", text: "Key skills" })),
        el("div", { class: "nh-quick-row" }, [el("a", { href: "#sec-emp", text: "Employment" }), el("a", { href: "#sec-emp", class: "action", text: "Add", onClick: (e) => { e.preventDefault(); openAddEmploymentModal(); } })]),
        el("div", { class: "nh-quick-row" }, [el("a", { href: "#sec-edu", text: "Education" }), el("a", { href: "#sec-edu", class: "action", text: "Add", onClick: (e) => { e.preventDefault(); openAddEducationModal(); } })]),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-itskills", text: "IT skills" })),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-projects", text: "Projects" })),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-summary", text: "Profile summary" })),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-accomplishments", text: "Accomplishments" })),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-career", text: "Career profile" })),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-personal", text: "Personal details" })),
        el("div", { class: "nh-quick-row" }, el("a", { href: "#sec-diversity", text: "Diversity & inclusion" })),
      ]),

      el("div", { class: "flex flex-col gap-4", style: "min-width:0;" }, [
        // Promo Strip
        el("div", { class: "nh-promo-banner", style: "padding:16px 22px;" }, [
          el("div", {}, [
            el("strong", { text: "Keep your RALT Hiring profile updated" }),
            el("div", { class: "text-xs text-muted mt-1", text: "Profiles above 80% completion get higher recruiter visibility." }),
          ]),
          el("a", { href: "/user/jobs.html", class: "nh-blue-pill", style: "padding:8px 20px;", text: "Browse jobs" }),
        ]),

        // Resume
        el("section", { id: "sec-resume", class: "nh-card" }, [
          el("h2", { style: "font-size:1.12rem;", text: "Resume" }),
          defaultResume
            ? el("div", { class: "flex justify-between items-center mt-3 flex-wrap gap-2" }, [
                el("div", {}, [
                  el("strong", { class: "text-sm", text: defaultResume.original_filename }),
                  el("div", { class: "text-xs text-muted mt-1", text: `Uploaded on ${formatDate(defaultResume.created_at)} · Scan: ${defaultResume.virus_scan_status}` }),
                ]),
                el("div", { class: "flex gap-2" }, [
                  el("button", { type: "button", class: "hh-icon-btn", "aria-label": "Download", text: "⬇", onClick: async () => { const { data } = await api.get(`/profiles/me/resumes/${defaultResume.id}/download-url/`); window.open(`${API_ORIGIN}${data.download_url}`, "_blank", "noopener"); } }),
                  el("button", { type: "button", class: "hh-icon-btn", "aria-label": "Delete", text: "🗑", onClick: async () => { if (await confirmDialog({ title: "Delete Resume", message: `Remove ${defaultResume.original_filename}?`, danger: true })) { await api.delete(`/profiles/me/resumes/${defaultResume.id}/`); reload(); } } }),
                ]),
              ])
            : el("p", { class: "text-sm text-muted mt-2", text: "No resume uploaded yet." }),
          dropBox,
        ]),

        // Headline
        el("section", { id: "sec-headline", class: "nh-card" }, [
          el("div", { class: "flex justify-between items-center" }, [
            el("h2", { style: "font-size:1.12rem;", text: "Resume headline" }),
            pencilBtn("Edit headline", openEditBasicModal),
          ]),
          el("p", { class: "text-sm mt-2", style: "color:var(--nh-sub);line-height:1.65;", text: profile.headline || "Add a crisp headline highlighting your core stack and experience." }),
        ]),

        // Key skills
        el("section", { id: "sec-skills", class: "nh-card" }, [
          el("div", { class: "flex justify-between items-center mb-3" }, [
            el("h2", { style: "font-size:1.12rem;", text: "Key skills" }),
            addLink("+ Add skills", openAddSkillModal),
          ]),
          el("div", { class: "flex gap-2 flex-wrap" }, (profile.skills || []).length
            ? (profile.skills || []).map((s) =>
                el("span", { class: "nh-pref-pill" }, [
                  s.skill_name,
                  el("button", { type: "button", text: "×", style: "border:0;background:none;cursor:pointer;font-weight:700;", onClick: async () => { await api.delete(`/profiles/me/skills/${s.id}/`); reload(); } }),
                ])
              )
            : el("span", { class: "text-sm text-muted", text: "No key skills added yet." })
          ),
          el("div", { class: "mt-4", style: "padding-top:12px;border-top:1px solid var(--nh-card-border);" }, [
            el("div", { class: "flex justify-between items-center mb-2 flex-wrap gap-2" }, [
              el("strong", { class: "text-sm", text: "Verified Skill Badges" }),
              el("a", { href: "/user/assessments.html", class: "text-xs fw-700", style: "color:var(--nh-blue);", text: "Take Skill Quiz →" }),
            ]),
            (profile.verified_badges || []).length
              ? el("div", { class: "flex gap-2 flex-wrap" }, profile.verified_badges.map((b) =>
                  el("span", { class: "hh-badge-verified", text: `✓ ${b.skill_name} · ${b.best_score_pct}%` })
                ))
              : el("span", { class: "text-xs text-muted", text: "Pass a short skill quiz to earn a recruiter-visible Verified Badge." }),
          ]),
        ]),

        // Employment
        el("section", { id: "sec-emp", class: "nh-card" }, [
          el("div", { class: "flex justify-between items-center mb-3" }, [
            el("h2", { style: "font-size:1.12rem;", text: "Employment" }),
            addLink("Add employment", openAddEmploymentModal),
          ]),
          ...(profile.experience || []).length
            ? (profile.experience || []).map((ex) =>
                el("div", { style: "padding:12px 0;border-bottom:1px solid var(--nh-card-border);" }, [
                  el("div", { class: "flex justify-between items-start gap-2" }, [
                    el("div", {}, [
                      el("strong", { class: "text-sm", text: ex.job_title }),
                      el("div", { class: "text-sm", style: "color:var(--nh-sub);", text: ex.company_name }),
                      el("div", { class: "text-xs text-muted mt-1", text: `${formatDate(ex.start_date)} to ${ex.is_current ? "Present" : formatDate(ex.end_date)}` }),
                      ex.description ? el("p", { class: "text-xs mt-2", style: "color:var(--nh-sub);line-height:1.6;", text: String(ex.description).replace(/<[^>]*>/g, "") }) : null,
                    ]),
                    el("button", { type: "button", class: "hh-icon-btn", style: "width:28px;height:28px;", "aria-label": "Delete employment", text: "🗑", onClick: async () => { await api.delete(`/profiles/me/experience/${ex.id}/`); reload(); } }),
                  ]),
                ])
              )
            : [el("p", { class: "text-sm text-muted", text: "Add your work experience." })],
        ]),

        // Education
        el("section", { id: "sec-edu", class: "nh-card" }, [
          el("div", { class: "flex justify-between items-center mb-3" }, [
            el("h2", { style: "font-size:1.12rem;", text: "Education" }),
            addLink("Add education", openAddEducationModal),
          ]),
          ...(profile.education || []).length
            ? (profile.education || []).map((ed) =>
                el("div", { class: "flex justify-between items-start gap-2", style: "padding:10px 0;border-bottom:1px solid var(--nh-card-border);" }, [
                  el("div", {}, [
                    el("strong", { class: "text-sm", text: `${ed.education_level_name}${ed.field_of_study ? ` · ${ed.field_of_study}` : ""}` }),
                    el("div", { class: "text-sm", style: "color:var(--nh-sub);", text: ed.institution }),
                    el("div", { class: "text-xs text-muted", text: `${ed.start_year}–${ed.end_year || "Present"}` }),
                  ]),
                  el("button", { type: "button", class: "hh-icon-btn", style: "width:28px;height:28px;", "aria-label": "Delete education", text: "🗑", onClick: async () => { await api.delete(`/profiles/me/education/${ed.id}/`); reload(); } }),
                ])
              )
            : [el("p", { class: "text-sm text-muted", text: "Add your education details." })],
        ]),

        // IT skills table (Screenshot 3)
        el("section", { id: "sec-itskills", class: "nh-card" }, [
          el("div", { class: "flex justify-between items-center mb-3" }, [
            el("h2", { style: "font-size:1.12rem;", text: "IT skills" }),
            addLink("Add details", () => openItSkillModal()),
          ]),
          itSkills.length
            ? el("div", { class: "hh-table-wrap" }, el("table", { class: "hh-table" }, [
                el("thead", {}, el("tr", {}, ["Skills", "Version", "Last used", "Experience", ""].map((h) => el("th", { text: h })))),
                el("tbody", {}, itSkills.map((row, idx) => el("tr", {}, [
                  el("td", { class: "fw-600", text: row.skill }),
                  el("td", { text: row.version || "-" }),
                  el("td", { text: row.last_used || "-" }),
                  el("td", { text: row.experience || "-" }),
                  el("td", {}, el("div", { class: "flex gap-1" }, [
                    pencilBtn("Edit IT skill", () => openItSkillModal(row, idx)),
                    el("button", { type: "button", class: "hh-icon-btn", style: "width:28px;height:28px;", text: "🗑", onClick: () => patchJsonSection("it_skills", itSkills.filter((_, i) => i !== idx), "Removed.") }),
                  ])),
                ]))),
              ]))
            : el("p", { class: "text-sm text-muted", text: "Add tools, versions, and years of hands-on experience." }),
        ]),

        // Projects (Screenshot 3)
        el("section", { id: "sec-projects", class: "nh-card" }, [
          el("div", { class: "flex justify-between items-center mb-3" }, [
            el("h2", { style: "font-size:1.12rem;", text: "Projects" }),
            addLink("Add project", () => openProjectModal()),
          ]),
          projects.length
            ? el("div", { class: "flex flex-col gap-3" }, projects.map((pr, idx) =>
                el("div", { style: "padding:10px 0;border-bottom:1px solid var(--nh-card-border);" }, [
                  el("div", { class: "flex justify-between items-start gap-2" }, [
                    el("div", {}, [
                      el("strong", { class: "text-sm", text: pr.title }),
                      pr.client ? el("div", { class: "text-sm", style: "color:var(--nh-sub);", text: pr.client }) : null,
                      pr.duration ? el("div", { class: "text-xs text-muted mt-1", text: pr.duration }) : null,
                      pr.description ? el("p", { class: "text-xs mt-2", style: "color:var(--nh-sub);line-height:1.6;", text: pr.description }) : null,
                    ]),
                    el("div", { class: "flex gap-1" }, [
                      pencilBtn("Edit project", () => openProjectModal(pr, idx)),
                      el("button", { type: "button", class: "hh-icon-btn", style: "width:28px;height:28px;", text: "🗑", onClick: () => patchJsonSection("projects", projects.filter((_, i) => i !== idx), "Removed.") }),
                    ]),
                  ]),
                ])
              ))
            : el("p", { class: "text-sm text-muted", text: "Showcase key projects you delivered." }),
        ]),

        // Profile summary
        el("section", { id: "sec-summary", class: "nh-card" }, [
          el("div", { class: "flex justify-between items-center" }, [
            el("h2", { style: "font-size:1.12rem;", text: "Profile summary" }),
            pencilBtn("Edit summary", openEditSummaryModal),
          ]),
          el("p", { class: "text-sm mt-2", style: "color:var(--nh-sub);line-height:1.65;", text: String(profile.summary || "Write a short summary about your experience and career goals.").replace(/<[^>]*>/g, "") }),
        ]),

        // Accomplishments (Screenshot 4)
        el("section", { id: "sec-accomplishments", class: "nh-card" }, [
          el("h2", { style: "font-size:1.12rem;margin-bottom:12px;", text: "Accomplishments" }),
          ...ACCOMPLISHMENT_BUCKETS.map(([key, label, hint]) => {
            const items = acc[key] || [];
            return el("div", { style: "padding:14px 0;border-bottom:1px solid var(--nh-card-border);" }, [
              el("div", { class: "flex justify-between items-start gap-2" }, [
                el("div", {}, [
                  el("strong", { class: "text-sm", text: label }),
                  el("div", { class: "text-xs text-muted", text: hint }),
                ]),
                addLink("Add", () => openAccomplishmentModal(key, label)),
              ]),
              ...items.map((it, idx) =>
                el("div", { class: "flex justify-between items-start gap-2 mt-2", style: "padding:8px 10px;background:var(--hh-surface-subtle);border-radius:10px;" }, [
                  el("div", {}, [
                    el("div", { class: "text-sm fw-600", text: it.title }),
                    it.issuer ? el("div", { class: "text-xs text-muted", text: it.issuer }) : null,
                    it.url ? el("a", { class: "text-xs", href: it.url, target: "_blank", rel: "noopener noreferrer", text: it.url }) : null,
                    it.description ? el("div", { class: "text-xs mt-1", style: "color:var(--nh-sub);", text: it.description }) : null,
                  ]),
                  el("button", {
                    type: "button", class: "hh-icon-btn", style: "width:26px;height:26px;", text: "×",
                    onClick: () => { const next = { ...acc, [key]: items.filter((_, i) => i !== idx) }; patchJsonSection("accomplishments", next, "Removed."); },
                  }),
                ])
              ),
            ]);
          }),
        ]),

        // Career profile (Screenshot 5)
        el("section", { id: "sec-career", class: "nh-card" }, [
          el("div", { class: "flex items-center gap-2 mb-4" }, [
            el("h2", { style: "font-size:1.12rem;", text: "Career profile" }),
            pencilBtn("Edit career profile", openCareerProfileModal),
          ]),
          el("div", { class: "hh-kpi-grid" }, [
            infoPair("Current industry", cp.current_industry),
            infoPair("Department", cp.department),
            infoPair("Role category", cp.role_category),
            infoPair("Job role", cp.job_role),
            infoPair("Desired job type", cp.desired_job_type),
            infoPair("Desired employment type", cp.desired_employment_type),
            infoPair("Preferred job role", cp.preferred_job_role),
            infoPair("Preferred work location", cp.preferred_locations),
            infoPair("Preferred annual salary", cp.preferred_salary),
            infoPair("Preferred shift", cp.preferred_shift),
          ]),
        ]),

        // Personal details + Languages table (Screenshot 5 & 6)
        el("section", { id: "sec-personal", class: "nh-card" }, [
          el("div", { class: "flex items-center gap-2 mb-4" }, [
            el("h2", { style: "font-size:1.12rem;", text: "Personal details" }),
            pencilBtn("Edit personal details", openPersonalDetailsModal),
          ]),
          el("div", { class: "hh-kpi-grid" }, [
            infoPair("Personal", pd.gender_marital),
            infoPair("Work permit", pd.work_permit),
            infoPair("Date of birth", pd.dob),
            infoPair("Address", pd.address),
            infoPair("Category", pd.category),
          ]),
          el("div", { class: "flex justify-between items-center mt-6 mb-3", style: "border-top:1px solid var(--nh-card-border);padding-top:18px;" }, [
            el("h3", { style: "font-size:1rem;", text: "Languages" }),
            addLink("Add languages", openAddLanguageModal),
          ]),
          langs.length
            ? el("div", { class: "hh-table-wrap" }, el("table", { class: "hh-table" }, [
                el("thead", {}, el("tr", {}, ["Language", "Proficiency", "Read", "Write", "Speak", ""].map((h) => el("th", { text: h })))),
                el("tbody", {}, langs.map((l, idx) => el("tr", {}, [
                  el("td", { class: "fw-600", text: l.language }),
                  el("td", { text: l.proficiency }),
                  el("td", { text: l.read ? "✓" : "—" }),
                  el("td", { text: l.write ? "✓" : "—" }),
                  el("td", { text: l.speak ? "✓" : "—" }),
                  el("td", {}, el("button", { type: "button", class: "hh-icon-btn", style: "width:26px;height:26px;", text: "×", onClick: () => patchJsonSection("languages", langs.filter((_, i) => i !== idx), "Removed.") })),
                ]))),
              ]))
            : el("p", { class: "text-sm text-muted", text: "Add languages you know." }),
        ]),

        // Diversity & inclusion (Screenshot 6)
        el("section", { id: "sec-diversity", class: "nh-card" }, [
          el("div", { class: "flex items-center justify-between" }, [
            el("div", { class: "flex items-center gap-2" }, [
              el("h2", { style: "font-size:1.12rem;", text: "Diversity & inclusion" }),
              pencilBtn("Edit diversity info", openDiversityModal),
            ]),
            el("span", { class: "hh-chip hh-chip-purple", text: "New" }),
          ]),
          el("p", { class: "text-xs text-muted mt-1 mb-3", text: "Share details to attract recruiters who value diverse backgrounds." }),
          el("div", { class: "flex flex-col gap-3" }, [
            infoPair("Disability status", di.disability),
            infoPair("Military experience", di.military),
            infoPair("Career break", di.career_break),
          ]),
        ]),
      ]),
    ])
  );
}

(async () => {
  await initUserPage();
  if (!(await requireRole(["job_seeker"]))) return;
  masters = await getMastersCached();
  await reload();
})();
