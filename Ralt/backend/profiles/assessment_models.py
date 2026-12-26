"""Skill assessments, MCQ questions, attempts, and verified skill badges."""

from __future__ import annotations

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from core.models import Skill, SoftDeleteModel, TimeStampedModel


class SkillAssessment(SoftDeleteModel):
    """Timed multiple-choice skill assessment awarding a verified profile badge on pass."""

    class Difficulty(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"

    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="assessments")
    title = models.CharField(max_length=140)
    slug = models.SlugField(max_length=160, unique=True)
    description = models.CharField(max_length=500, blank=True)
    difficulty = models.CharField(
        max_length=20, choices=Difficulty.choices, default=Difficulty.INTERMEDIATE
    )
    duration_minutes = models.PositiveSmallIntegerField(
        default=10, validators=[MinValueValidator(2), MaxValueValidator(60)]
    )
    pass_percentage = models.PositiveSmallIntegerField(
        default=70, validators=[MinValueValidator(40), MaxValueValidator(100)]
    )
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "profiles_skill_assessment"
        ordering = ["title"]

    def __str__(self) -> str:
        return f"{self.title} ({self.skill.name})"


class AssessmentQuestion(TimeStampedModel):
    """Single MCQ question for a SkillAssessment (correct_index never sent before submit)."""

    assessment = models.ForeignKey(
        SkillAssessment, on_delete=models.CASCADE, related_name="questions"
    )
    prompt = models.TextField(max_length=1000)
    options = models.JSONField(default=list)
    correct_index = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(5)]
    )
    explanation = models.CharField(max_length=400, blank=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "profiles_assessment_question"
        ordering = ["display_order", "id"]

    def __str__(self) -> str:
        return f"Q{self.display_order} ({self.assessment_id}): {self.prompt[:40]}"


class AssessmentAttempt(TimeStampedModel):
    """Candidate's timed quiz attempt scored strictly server-side."""

    class Status(models.TextChoices):
        IN_PROGRESS = "in_progress", "In Progress"
        SUBMITTED = "submitted", "Submitted"
        EXPIRED = "expired", "Expired"

    assessment = models.ForeignKey(
        SkillAssessment, on_delete=models.CASCADE, related_name="attempts"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assessment_attempts"
    )
    started_at = models.DateTimeField(auto_now_add=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    answers = models.JSONField(default=dict, blank=True)
    score_pct = models.PositiveSmallIntegerField(default=0)
    correct_count = models.PositiveSmallIntegerField(default=0)
    total_questions = models.PositiveSmallIntegerField(default=0)
    passed = models.BooleanField(default=False)
    badge_awarded = models.BooleanField(default=False)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.IN_PROGRESS
    )

    class Meta:
        db_table = "profiles_assessment_attempt"
        ordering = ["-started_at"]
        indexes = [
            models.Index(fields=["user", "assessment", "-started_at"], name="idx_att_user_assmt"),
        ]

    def __str__(self) -> str:
        return f"Attempt #{self.pk}: u={self.user_id} a={self.assessment_id} ({self.score_pct}%)"


class VerifiedSkillBadge(TimeStampedModel):
    """Tamper-evident badge earned by passing a SkillAssessment."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="verified_badges"
    )
    skill = models.ForeignKey(
        Skill, on_delete=models.CASCADE, related_name="verified_badges"
    )
    assessment = models.ForeignKey(
        SkillAssessment, on_delete=models.SET_NULL, null=True, blank=True, related_name="badges_issued"
    )
    best_score_pct = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(100)]
    )
    earned_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "profiles_verified_skill_badge"
        ordering = ["-earned_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "skill"], name="uniq_verified_badge_user_skill")
        ]

    def __str__(self) -> str:
        return f"Badge {self.skill.name} ({self.best_score_pct}%) -> u={self.user_id}"
