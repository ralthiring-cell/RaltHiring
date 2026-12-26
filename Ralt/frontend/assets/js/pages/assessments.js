/**
 * Skill Assessments catalog, timed quiz runner, and server-graded review screen.
 * Strictly XSS-safe: uses el() and textContent everywhere.
 */
import { toast } from "../components/toast.js";
import { createErrorState, setButtonLoading } from "../components/ui.js";
import { api } from "../core/api.js";
import { isAuthenticated } from "../core/auth.js";
import { clearChildren, el, formatDate } from "../core/utils.js";
import { initUserPage } from "./pageShell.js";

let timerHandle = null;

function stopTimer() {
  if (timerHandle) {
    clearInterval(timerHandle);
    timerHandle = null;
  }
}

function formatClock(seconds) {
  const s = Math.max(0, Math.floor(seconds));
  const mm = String(Math.floor(s / 60)).padStart(2, "0");
  const ss = String(s % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

function renderBadgeSummary(badges) {
  const host = document.getElementById("my-badges-summary");
  clearChildren(host);
  if (!isAuthenticated()) {
    host.append(
      el("a", { href: "/user/login.html?next=/user/assessments.html", class: "nh-blue-pill", text: "Sign in to earn badges" })
    );
    return;
  }
  if (!badges.length) {
    host.append(el("span", { class: "hh-chip", text: "0 verified badges yet" }));
    return;
  }
  badges.forEach((b) => {
    host.append(el("span", { class: "hh-badge-verified", text: `✓ ${b.skill_name} · ${b.best_score_pct}%` }));
  });
}

function renderCatalog(assessments) {
  stopTimer();
  const stage = document.getElementById("assessments-stage");
  clearChildren(stage);
  const grid = el("div", { class: "hh-quiz-grid" });

  assessments.forEach((a) => {
    const startBtn = el("button", {
      type: "button",
      class: a.user_badge ? "hh-btn hh-btn-sm hh-btn-outline" : "nh-blue-pill",
      style: a.user_badge ? "" : "padding:8px 18px;font-size:0.85rem;",
      text: a.user_badge ? "Retake to Improve" : "Start Assessment",
      onClick: async () => {
        if (!isAuthenticated()) {
          window.location.href = `/user/login.html?next=${encodeURIComponent("/user/assessments.html")}`;
          return;
        }
        setButtonLoading(startBtn, true);
        try {
          const { data } = await api.post(`/assessments/${encodeURIComponent(a.slug)}/start/`, {});
          renderQuizRunner(data);
        } catch (err) {
          toast.error(err.message);
          setButtonLoading(startBtn, false);
        }
      },
    });

    grid.append(
      el("article", { class: "hh-quiz-card" }, [
        el("div", { class: "flex justify-between items-start gap-2" }, [
          el("span", { class: "hh-chip hh-chip-primary", text: a.skill_name }),
          el("span", { class: "hh-chip", text: a.difficulty_label }),
        ]),
        el("h2", { style: "font-size:1.12rem;color:var(--nh-ink);", text: a.title }),
        el("p", { class: "text-sm text-muted", style: "flex:1;line-height:1.55;", text: a.description }),
        el("div", { class: "text-xs text-muted flex gap-3 flex-wrap" }, [
          el("span", { text: `📝 ${a.question_count} questions` }),
          el("span", { text: `⏱ ${a.duration_minutes} mins` }),
          el("span", { text: `🎯 Pass: ${a.pass_percentage}%` }),
        ]),
        a.user_badge
          ? el("div", { class: "hh-badge-verified", style: "align-self:flex-start;", text: `✓ Earned · Best ${a.user_badge.best_score_pct}%` })
          : null,
        el("div", { class: "mt-1" }, [startBtn]),
      ])
    );
  });

  stage.append(grid);
}

function renderQuizRunner(session) {
  stopTimer();
  const stage = document.getElementById("assessments-stage");
  const answers = {};
  const expiresMs = new Date(session.expires_at).getTime();

  const timerPill = el("span", { class: "hh-quiz-timer", text: formatClock((expiresMs - Date.now()) / 1000) });
  const submitBtn = el("button", { type: "button", class: "nh-blue-pill", text: "Submit Answers" });
  const cancelBtn = el("button", {
    type: "button",
    class: "hh-btn hh-btn-sm hh-btn-outline",
    text: "← Back to Catalog",
    onClick: () => loadAll(),
  });

  const progressText = el("span", { class: "text-sm text-muted", text: `0 / ${session.questions.length} answered` });

  const doSubmit = async () => {
    stopTimer();
    setButtonLoading(submitBtn, true);
    try {
      const { data } = await api.post(`/assessments/attempts/${session.attempt_id}/submit/`, { answers });
      if (data.passed) toast.success(`Passed with ${data.score_pct}%! Verified ${data.skill_name} badge earned.`);
      else toast.info(`Scored ${data.score_pct}% (pass mark: ${data.pass_percentage}%). Review the explanations below.`);
      renderResultReview(data);
    } catch (err) {
      toast.error(err.message);
      setButtonLoading(submitBtn, false);
    }
  };

  submitBtn.addEventListener("click", doSubmit);

  const qCards = session.questions.map((q, qIdx) => {
    const optButtons = [];
    const optsWrap = el(
      "div",
      { class: "flex flex-col gap-2 mt-3" },
      (q.options || []).map((optText, oIdx) => {
        const btn = el("button", {
          type: "button",
          class: "hh-quiz-option",
          onClick: () => {
            answers[String(q.id)] = oIdx;
            optButtons.forEach((b, idx) => b.classList.toggle("selected", idx === oIdx));
            progressText.textContent = `${Object.keys(answers).length} / ${session.questions.length} answered`;
          },
        }, [
          el("span", { class: "fw-700 text-xs", style: "width:22px;height:22px;border-radius:999px;background:var(--hh-surface-subtle);display:inline-flex;align-items:center;justify-content:center;flex-shrink:0;", text: String.fromCharCode(65 + oIdx) }),
          el("span", { class: "text-sm", text: optText }),
        ]);
        optButtons.push(btn);
        return btn;
      })
    );

    return el("div", { class: "nh-card", style: "padding:22px;" }, [
      el("div", { class: "text-xs fw-700", style: "color:var(--nh-blue);", text: `Question ${qIdx + 1} of ${session.questions.length}` }),
      el("h3", { class: "mt-1", style: "font-size:1.05rem;line-height:1.45;", text: q.prompt }),
      optsWrap,
    ]);
  });

  stage.replaceChildren(
    el("div", { class: "nh-card mb-4", style: "padding:16px 20px;position:sticky;top:72px;z-index:20;display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:12px;" }, [
      el("div", {}, [
        el("strong", { text: session.assessment.title }),
        el("div", { class: "text-xs text-muted", text: `Pass threshold: ${session.assessment.pass_percentage}% · ` }, [progressText]),
      ]),
      el("div", { class: "flex items-center gap-3" }, [timerPill, cancelBtn, submitBtn]),
    ]),
    el("div", { class: "flex flex-col gap-4" }, qCards),
    el("div", { class: "mt-5 flex justify-end" }, [submitBtn.cloneNode(true)])
  );

  // Wire bottom submit button
  stage.lastChild.firstChild.addEventListener("click", doSubmit);

  timerHandle = setInterval(() => {
    const remaining = (expiresMs - Date.now()) / 1000;
    timerPill.textContent = formatClock(remaining);
    timerPill.classList.toggle("urgent", remaining <= 60);
    if (remaining <= 0) {
      toast.warning("Time is up — submitting your answers automatically.");
      doSubmit();
    }
  }, 1000);
}

function renderResultReview(result) {
  stopTimer();
  const stage = document.getElementById("assessments-stage");
  const passed = Boolean(result.passed);

  stage.replaceChildren(
    el("div", {
      class: "nh-card mb-5",
      style: `padding:28px;border:2px solid ${passed ? "#86efac" : "#fde68a"};background:${passed ? "#f0fdf4" : "#fffbeb"};`,
    }, [
      el("div", { class: "flex justify-between items-center flex-wrap gap-4" }, [
        el("div", {}, [
          el("span", {
            class: `hh-chip ${passed ? "hh-chip-success" : "hh-chip-warning"}`,
            text: result.timed_out ? "Timed Out" : passed ? "Verified Badge Earned!" : "Keep Practicing",
          }),
          el("h2", { class: "mt-2", style: "font-size:1.6rem;", text: `${result.score_pct}% (${result.correct_count}/${result.total_questions} correct)` }),
          el("p", { class: "text-sm text-muted mt-1", text: `${result.assessment_title} · Pass mark: ${result.pass_percentage}%` }),
        ]),
        el("div", { class: "flex gap-2 flex-wrap" }, [
          passed ? el("a", { href: "/user/profile.html", class: "nh-blue-pill", text: "View Badge on Profile" }) : null,
          el("button", { type: "button", class: "hh-btn hh-btn-outline", text: "Back to Assessments", onClick: () => loadAll() }),
        ]),
      ]),
    ]),
    el("div", { class: "flex flex-col gap-3" }, (result.review || []).map((r, idx) =>
      el("div", { class: "nh-card", style: "padding:18px;" }, [
        el("div", { class: "flex justify-between gap-2 items-center" }, [
          el("strong", { class: "text-sm", text: `Q${idx + 1}. ${r.prompt}` }),
          el("span", { class: `hh-chip ${r.is_correct ? "hh-chip-success" : "hh-chip-danger"}`, text: r.is_correct ? "✓ Correct" : "✗ Incorrect" }),
        ]),
        el("div", { class: "flex flex-col gap-2 mt-3" }, (r.options || []).map((opt, oIdx) => {
          const isCorrect = oIdx === r.correct_index;
          const isWrongChosen = oIdx === r.chosen_index && !isCorrect;
          return el("div", {
            class: `hh-quiz-option ${isCorrect ? "correct" : isWrongChosen ? "wrong" : ""}`,
            style: "cursor:default;padding:9px 12px;",
            text: `${String.fromCharCode(65 + oIdx)}. ${opt}${isCorrect ? " (Correct)" : isWrongChosen ? " (Your answer)" : ""}`,
          });
        })),
        r.explanation ? el("div", { class: "text-xs text-muted mt-2", text: `Explanation: ${r.explanation}` }) : null,
      ])
    ))
  );
  // Refresh badges & attempts silently
  refreshSidebarData();
}

async function refreshSidebarData() {
  if (!isAuthenticated()) return;
  try {
    const [bRes, aRes] = await Promise.all([api.get("/assessments/my-badges/"), api.get("/assessments/attempts/")]);
    renderBadgeSummary(bRes.data || []);
    const sec = document.getElementById("attempts-section");
    const list = document.getElementById("attempts-list");
    const attempts = aRes.data || [];
    sec.classList.toggle("hidden", !attempts.length);
    clearChildren(list);
    attempts.slice(0, 8).forEach((at) => {
      list.append(
        el("div", { class: "nh-card", style: "padding:14px 18px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:center;" }, [
          el("div", {}, [
            el("strong", { class: "text-sm", text: at.assessment_title }),
            el("div", { class: "text-xs text-muted", text: `${at.skill_name} · ${formatDate(at.started_at)}` }),
          ]),
          el("div", { class: "flex gap-2 items-center" }, [
            el("span", { class: `hh-chip ${at.passed ? "hh-chip-success" : "hh-chip-warning"}`, text: `${at.score_pct}% · ${at.passed ? "Passed" : "Not passed"}` }),
          ]),
        ])
      );
    });
  } catch { /* silent */ }
}

async function loadAll() {
  const stage = document.getElementById("assessments-stage");
  try {
    const { data } = await api.get("/assessments/");
    renderCatalog(data || []);
    await refreshSidebarData();
  } catch (err) {
    stage.replaceChildren(createErrorState({ message: err.message, onRetry: loadAll }));
  }
}

(async () => {
  await initUserPage();
  await loadAll();
})();
