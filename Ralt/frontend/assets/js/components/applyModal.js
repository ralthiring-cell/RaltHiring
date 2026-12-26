/**
 * Shared Apply Modal: resume select/inline PDF-DOCX upload, cover letter,
 * expected CTC, dynamic screening questions, inline validation, and submit.
 */
import { api } from "../core/api.js";
import { isAuthenticated } from "../core/auth.js";
import { el } from "../core/utils.js";
import { validateResumeFile } from "../core/validators.js";
import { openModal } from "./modal.js";
import { toast } from "./toast.js";
import { setButtonLoading } from "./ui.js";

export async function openApplyModal(job, { onApplied } = {}) {
  if (!isAuthenticated()) {
    toast.info("Please log in to apply for jobs.");
    const next = encodeURIComponent(window.location.pathname + window.location.search);
    window.location.href = `/user/login.html?next=${next}`;
    return;
  }

  let resumes = [];
  let questions = job.screening_questions || [];
  try {
    const [rRes, jRes] = await Promise.all([
      api.get("/profiles/me/resumes/"),
      questions.length ? Promise.resolve({ data: job }) : api.get(`/jobs/${encodeURIComponent(job.slug)}/`),
    ]);
    resumes = rRes.data || [];
    questions = jRes.data?.screening_questions || [];
  } catch (err) {
    toast.error(err.message || "Could not prepare application form.");
    return;
  }

  const formErr = el("div", { class: "hh-field-error mb-2", role: "alert" });
  const resumeSelect = el(
    "select",
    { class: "hh-select", id: "apply-resume-select" },
    resumes.length
      ? resumes.map((r) =>
          el("option", { value: String(r.id), selected: r.is_default, text: `${r.title} (${r.original_filename})${r.is_default ? " — Default" : ""}` })
        )
      : el("option", { value: "", text: "No resume uploaded yet — upload below" })
  );

  const fileInput = el("input", {
    type: "file",
    class: "hh-input",
    id: "apply-new-resume",
    accept: ".pdf,.docx",
  });
  const coverInput = el("textarea", {
    class: "hh-textarea",
    id: "apply-cover",
    rows: "4",
    placeholder: "Highlight why you're a strong fit for this role...",
  });
  const ctcInput = el("input", {
    type: "number",
    step: "0.5",
    min: "0",
    class: "hh-input",
    id: "apply-ctc",
    placeholder: "e.g., 18",
  });

  const qInputs = [];
  const qSection = questions.length
    ? el("div", { class: "mt-4" }, [
        el("h4", { class: "text-sm fw-700 mb-2", text: "Screening Questions" }),
        ...questions.map((q) => {
          let control;
          if (q.question_type === "yes_no") {
            control = el("select", { class: "hh-select", required: q.is_required }, [
              el("option", { value: "", text: "Select..." }),
              el("option", { value: "Yes", text: "Yes" }),
              el("option", { value: "No", text: "No" }),
            ]);
          } else if (q.question_type === "textarea") {
            control = el("textarea", { class: "hh-textarea", rows: "2", required: q.is_required });
          } else if (q.question_type === "number") {
            control = el("input", { type: "number", class: "hh-input", required: q.is_required });
          } else if (q.question_type === "choice" && Array.isArray(q.options)) {
            control = el("select", { class: "hh-select", required: q.is_required }, [
              el("option", { value: "", text: "Select..." }),
              ...q.options.map((o) => el("option", { value: String(o), text: String(o) })),
            ]);
          } else {
            control = el("input", { type: "text", class: "hh-input", required: q.is_required });
          }
          qInputs.push({ question: q, control });
          return el("div", { class: "hh-field" }, [
            el("label", { class: "hh-label", text: `${q.question_text}${q.is_required ? " *" : ""}` }),
            control,
          ]);
        }),
      ])
    : null;

  const submitBtn = el("button", { type: "button", class: "hh-btn hh-btn-primary", text: "Submit Application" });
  const body = el("form", { id: "apply-form", novalidate: true }, [
    formErr,
    el("div", { class: "text-sm text-muted mb-4", text: `Applying to ${job.title} at ${job.company?.name || ""}` }),
    el("div", { class: "hh-field" }, [el("label", { class: "hh-label", for: "apply-resume-select", text: "Select Resume *" }), resumeSelect]),
    el("div", { class: "hh-field" }, [el("label", { class: "hh-label", for: "apply-new-resume", text: "Or Upload New Resume (PDF/DOCX, max 5 MB)" }), fileInput]),
    el("div", { class: "hh-field" }, [el("label", { class: "hh-label", for: "apply-ctc", text: "Expected CTC (LPA)" }), ctcInput]),
    el("div", { class: "hh-field" }, [el("label", { class: "hh-label", for: "apply-cover", text: "Cover Letter (optional)" }), coverInput]),
    qSection,
  ]);

  const modal = openModal({
    title: "Apply for Job",
    body,
    footer: [
      el("button", { type: "button", class: "hh-btn hh-btn-outline", text: "Cancel", onClick: () => modal.close() }),
      submitBtn,
    ],
  });

  submitBtn.addEventListener("click", async () => {
    formErr.textContent = "";
    setButtonLoading(submitBtn, true, "Submitting...");
    try {
      let resumeId = resumeSelect.value ? Number(resumeSelect.value) : null;
      const newFile = fileInput.files?.[0];
      if (newFile) {
        const fErr = validateResumeFile(newFile);
        if (fErr) throw new Error(fErr);
        const fd = new FormData();
        fd.append("file", newFile);
        fd.append("title", newFile.name.replace(/\.[^.]+$/, ""));
        fd.append("is_default", "true");
        const { data: uploaded } = await api.upload("/profiles/me/resumes/", fd);
        resumeId = uploaded.id;
      }
      if (!resumeId) throw new Error("Please select or upload a resume.");

      const screeningAnswers = [];
      for (const item of qInputs) {
        const val = item.control.value.trim();
        if (item.question.is_required && !val) {
          throw new Error(`Please answer: ${item.question.question_text}`);
        }
        if (val) screeningAnswers.push({ question_id: item.question.id, answer_text: val });
      }

      await api.post("/applications/", {
        job_slug: job.slug,
        resume_id: resumeId,
        cover_letter: coverInput.value.trim(),
        expected_ctc_lpa: ctcInput.value ? Number(ctcInput.value) : null,
        screening_answers: screeningAnswers,
      });

      toast.success("Application submitted successfully!");
      modal.close();
      if (typeof onApplied === "function") onApplied(job);
    } catch (err) {
      formErr.textContent = err.message || "Could not submit application.";
    } finally {
      setButtonLoading(submitBtn, false);
    }
  });
}
