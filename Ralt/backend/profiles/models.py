"""Job seeker profile, private resume storage metadata, skills, education & experience."""

from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q

from core.models import EducationLevel, Location, Skill, SoftDeleteModel, TimeStampedModel


def get_private_resume_storage():
    """Private storage backend (S3 private bucket when enabled, else local non-public disk)."""
    from core.storage import get_private_storage

    return get_private_storage()


def resume_upload_path(instance: Resume, filename: str) -> str:
    ext = Path(filename).suffix.lower()[:10]
    return f"resumes/{instance.profile_id}/{uuid.uuid4().hex}{ext}"


def photo_upload_path(instance: JobSeekerProfile, filename: str) -> str:
    ext = Path(filename).suffix.lower()[:10]
    return f"avatars/{instance.user_id}/{uuid.uuid4().hex}{ext}"


class JobSeekerProfile(SoftDeleteModel):
    """Extended profile for job_seeker users."""

    class NoticePeriod(models.TextChoices):
        IMMEDIATE = "immediate", "Immediate"
        DAYS_15 = "15_days", "15 Days"
        DAYS_30 = "30_days", "30 Days"
        DAYS_60 = "60_days", "60 Days"
        DAYS_90 = "90_days", "90 Days"
        SERVING = "serving", "Serving Notice"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="seeker_profile",
    )
    headline = models.CharField(max_length=160, blank=True)
    summary = models.TextField(max_length=3000, blank=True)
    location = models.ForeignKey(
        Location,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_seekers",
    )
    total_experience_years = models.DecimalField(
        max_digits=4,
        decimal_places=1,
        default=0,
        validators=[MinValueValidator(0), MaxValueValidator(60)],
    )
    current_ctc_lpa = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    expected_ctc_lpa = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    notice_period = models.CharField(
        max_length=20, choices=NoticePeriod.choices, default=NoticePeriod.DAYS_30
    )
    is_open_to_work = models.BooleanField(default=True)
    linkedin_url = models.URLField(max_length=300, blank=True)
    github_url = models.URLField(max_length=300, blank=True)
    portfolio_url = models.URLField(max_length=300, blank=True)
    photo = models.ImageField(upload_to=photo_upload_path, blank=True, null=True)
    profile_completion_pct = models.PositiveSmallIntegerField(
        default=0, validators=[MinValueValidator(0), MaxValueValidator(100)]
    )

    # Extended Naukri-style profile sections (persisted as structured JSON)
    it_skills = models.JSONField(default=list, blank=True)
    projects = models.JSONField(default=list, blank=True)
    accomplishments = models.JSONField(default=dict, blank=True)
    career_profile = models.JSONField(default=dict, blank=True)
    personal_details = models.JSONField(default=dict, blank=True)
    languages = models.JSONField(default=list, blank=True)
    diversity_info = models.JSONField(default=dict, blank=True)

    skills = models.ManyToManyField(
        Skill,
        through="CandidateSkill",
        related_name="candidates",
        blank=True,
    )

    class Meta:
        db_table = "profiles_job_seeker"
        constraints = [
            CheckConstraint(
                condition=Q(profile_completion_pct__gte=0) & Q(profile_completion_pct__lte=100),
                name="chk_profile_completion_0_100",
            ),
            CheckConstraint(
                condition=Q(current_ctc_lpa__isnull=True) | Q(current_ctc_lpa__gte=0),
                name="chk_profile_current_ctc_nonneg",
            ),
            CheckConstraint(
                condition=Q(expected_ctc_lpa__isnull=True) | Q(expected_ctc_lpa__gte=0),
                name="chk_profile_expected_ctc_nonneg",
            ),
        ]

    def __str__(self) -> str:
        return f"Profile<{self.user_id}>"


class Resume(SoftDeleteModel):
    """Uploaded PDF/DOCX resume kept in private storage with scan & parse metadata."""

    class ScanStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        CLEAN = "clean", "Clean"
        INFECTED = "infected", "Infected"
        FAILED = "failed", "Failed"

    class ParseStatus(models.TextChoices):
        PENDING = "pending", "Pending"
        PROCESSING = "processing", "Processing"
        DONE = "done", "Done"
        FAILED = "failed", "Failed"

    profile = models.ForeignKey(
        JobSeekerProfile,
        on_delete=models.CASCADE,
        related_name="resumes",
    )
    title = models.CharField(max_length=120)
    original_filename = models.CharField(max_length=255)
    file = models.FileField(storage=get_private_resume_storage, upload_to=resume_upload_path)
    mime_type = models.CharField(max_length=100)
    file_size_bytes = models.PositiveIntegerField()
    sha256_hash = models.CharField(max_length=64, db_index=True)
    is_default = models.BooleanField(default=False)
    virus_scan_status = models.CharField(
        max_length=20, choices=ScanStatus.choices, default=ScanStatus.PENDING
    )
    parse_status = models.CharField(
        max_length=20, choices=ParseStatus.choices, default=ParseStatus.PENDING
    )
    parsed_data = models.JSONField(default=dict, blank=True)

    class Meta:
        db_table = "profiles_resume"
        ordering = ["-is_default", "-created_at"]
        indexes = [
            models.Index(
                fields=["profile", "is_default", "is_deleted"], name="idx_resume_profile_default"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.original_filename})"


class CandidateSkill(TimeStampedModel):
    """Through table linking a job seeker profile to normalized skills."""

    class Proficiency(models.TextChoices):
        BEGINNER = "beginner", "Beginner"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"
        EXPERT = "expert", "Expert"

    profile = models.ForeignKey(
        JobSeekerProfile, on_delete=models.CASCADE, related_name="skill_entries"
    )
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="candidate_entries")
    proficiency = models.CharField(
        max_length=20, choices=Proficiency.choices, default=Proficiency.INTERMEDIATE
    )
    years_used = models.DecimalField(
        max_digits=4, decimal_places=1, default=0, validators=[MinValueValidator(0)]
    )

    class Meta:
        db_table = "profiles_candidate_skill"
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "skill"], name="uniq_candidate_profile_skill"
            )
        ]

    def __str__(self) -> str:
        return f"{self.profile_id}:{self.skill_id}"


class Education(TimeStampedModel):
    """Academic qualification entry for a job seeker."""

    profile = models.ForeignKey(
        JobSeekerProfile, on_delete=models.CASCADE, related_name="education_entries"
    )
    education_level = models.ForeignKey(
        EducationLevel, on_delete=models.PROTECT, related_name="candidate_educations"
    )
    institution = models.CharField(max_length=180)
    field_of_study = models.CharField(max_length=140, blank=True)
    start_year = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1950), MaxValueValidator(2035)]
    )
    end_year = models.PositiveSmallIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1950), MaxValueValidator(2040)]
    )
    grade = models.CharField(max_length=40, blank=True)
    is_current = models.BooleanField(default=False)

    class Meta:
        db_table = "profiles_education"
        ordering = ["-is_current", "-end_year", "-start_year"]

    def __str__(self) -> str:
        return f"{self.institution} ({self.start_year})"


class WorkExperience(TimeStampedModel):
    """Employment history entry for a job seeker."""

    profile = models.ForeignKey(
        JobSeekerProfile, on_delete=models.CASCADE, related_name="experience_entries"
    )
    company_name = models.CharField(max_length=160)
    job_title = models.CharField(max_length=140)
    location_text = models.CharField(max_length=120, blank=True)
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    description = models.TextField(max_length=2500, blank=True)

    class Meta:
        db_table = "profiles_work_experience"
        ordering = ["-is_current", "-start_date"]

    def __str__(self) -> str:
        return f"{self.job_title} @ {self.company_name}"


# Re-export assessment models so Django migrations auto-discover them under `profiles`.
from profiles.assessment_models import (  # noqa: E402, F401
    AssessmentAttempt,
    AssessmentQuestion,
    SkillAssessment,
    VerifiedSkillBadge,
)
