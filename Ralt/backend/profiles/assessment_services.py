"""Services for starting, grading, and awarding Verified Skill Badges."""

from __future__ import annotations

from datetime import timedelta
from typing import Any

from django.db import transaction
from django.http import HttpRequest
from django.utils import timezone

from accounts.models import User
from core.exceptions import ConflictAppError, NotFoundAppError, ValidationAppError
from core.services import record_audit_log
from notifications.models import Notification
from notifications.services import create_notification
from profiles.assessment_models import (
    AssessmentAttempt,
    SkillAssessment,
    VerifiedSkillBadge,
)
from profiles.models import CandidateSkill, JobSeekerProfile


@transaction.atomic
def start_assessment_attempt(
    *,
    user: User,
    slug: str,
    request: HttpRequest | None = None,
) -> tuple[AssessmentAttempt, list[dict[str, Any]]]:
    """Start a timed attempt and return sanitized questions (NEVER including correct_index)."""
    assessment = (
        SkillAssessment.objects.select_related("skill")
        .prefetch_related("questions")
        .filter(slug=slug, is_active=True)
        .first()
    )
    if assessment is None:
        raise NotFoundAppError("Skill assessment not found.")

    questions = list(assessment.questions.order_by("display_order", "id"))
    if not questions:
        raise ValidationAppError("This assessment has no questions yet.")

    attempt = AssessmentAttempt.objects.create(
        assessment=assessment,
        user=user,
        total_questions=len(questions),
        status=AssessmentAttempt.Status.IN_PROGRESS,
    )
    sanitized_questions = [
        {
            "id": q.id,
            "prompt": q.prompt,
            "options": q.options,
            "display_order": q.display_order,
        }
        for q in questions
    ]
    record_audit_log(
        actor=user,
        action="ASSESSMENT_STARTED",
        entity_type="AssessmentAttempt",
        entity_id=attempt.id,
        description=f"assessment={assessment.slug}",
        request=request,
    )
    return attempt, sanitized_questions


@transaction.atomic
def submit_assessment_attempt(
    *,
    user: User,
    attempt_id: int,
    answers: dict[str, int],
    request: HttpRequest | None = None,
) -> dict[str, Any]:
    """Grade an attempt server-side, enforce timer & ownership, and award badge if passed."""
    attempt = (
        AssessmentAttempt.objects.select_for_update()
        .select_related("assessment", "assessment__skill")
        .filter(pk=attempt_id, user=user)
        .first()
    )
    if attempt is None:
        raise NotFoundAppError("Assessment attempt not found.")
    if attempt.status != AssessmentAttempt.Status.IN_PROGRESS:
        raise ConflictAppError("This assessment attempt has already been submitted.")

    assessment = attempt.assessment
    now = timezone.now()
    # Allow 60s network grace beyond advertised duration
    deadline = attempt.started_at + timedelta(minutes=int(assessment.duration_minutes), seconds=60)
    timed_out = now > deadline

    questions = list(assessment.questions.order_by("display_order", "id"))
    normalized_answers: dict[str, int] = {}
    for k, v in (answers or {}).items():
        try:
            normalized_answers[str(int(k))] = int(v)
        except (TypeError, ValueError):
            continue

    correct_count = 0
    review: list[dict[str, Any]] = []
    for q in questions:
        chosen = normalized_answers.get(str(q.id))
        is_correct = chosen is not None and chosen == q.correct_index
        if is_correct:
            correct_count += 1
        review.append(
            {
                "question_id": q.id,
                "prompt": q.prompt,
                "options": q.options,
                "chosen_index": chosen,
                "correct_index": q.correct_index,
                "is_correct": is_correct,
                "explanation": q.explanation,
            }
        )

    total_q = len(questions)
    score_pct = int(round((correct_count / total_q) * 100)) if total_q else 0
    passed = (not timed_out) and (score_pct >= assessment.pass_percentage)

    badge_awarded = False
    badge_obj: VerifiedSkillBadge | None = None
    if passed:
        badge_obj, created = VerifiedSkillBadge.objects.get_or_create(
            user=user,
            skill=assessment.skill,
            defaults={
                "assessment": assessment,
                "best_score_pct": score_pct,
            },
        )
        if not created and score_pct > badge_obj.best_score_pct:
            badge_obj.best_score_pct = score_pct
            badge_obj.assessment = assessment
            badge_obj.save(update_fields=["best_score_pct", "assessment", "updated_at"])
        badge_awarded = True

        # Ensure skill is automatically linked on job seeker profile too
        profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
        CandidateSkill.objects.get_or_create(
            profile=profile,
            skill=assessment.skill,
            defaults={
                "proficiency": (
                    CandidateSkill.Proficiency.EXPERT
                    if score_pct >= 90
                    else CandidateSkill.Proficiency.ADVANCED
                ),
                "years_used": max(profile.total_experience_years or 1, 1),
            },
        )

        create_notification(
            user=user,
            notif_type=Notification.Type.SKILL_BADGE,
            title=f"Verified Badge Earned: {assessment.skill.name}",
            body=(
                f"Congrats! You scored {score_pct}% on {assessment.title} and earned a "
                f"Verified {assessment.skill.name} badge on your profile."
            ),
            link="/user/profile.html",
            metadata={"skill": assessment.skill.slug, "score_pct": score_pct},
        )

    attempt.answers = normalized_answers
    attempt.correct_count = correct_count
    attempt.total_questions = total_q
    attempt.score_pct = score_pct
    attempt.passed = passed
    attempt.badge_awarded = badge_awarded
    attempt.submitted_at = now
    attempt.status = (
        AssessmentAttempt.Status.EXPIRED if timed_out else AssessmentAttempt.Status.SUBMITTED
    )
    attempt.save()

    record_audit_log(
        actor=user,
        action="ASSESSMENT_SUBMITTED",
        entity_type="AssessmentAttempt",
        entity_id=attempt.id,
        description=f"assessment={assessment.slug} score={score_pct}% passed={passed}",
        request=request,
    )

    return {
        "attempt_id": attempt.id,
        "assessment_slug": assessment.slug,
        "assessment_title": assessment.title,
        "skill_name": assessment.skill.name,
        "skill_slug": assessment.skill.slug,
        "status": attempt.status,
        "timed_out": timed_out,
        "correct_count": correct_count,
        "total_questions": total_q,
        "score_pct": score_pct,
        "pass_percentage": assessment.pass_percentage,
        "passed": passed,
        "badge_awarded": badge_awarded,
        "badge_best_score": badge_obj.best_score_pct if badge_obj else None,
        "review": review,
    }
