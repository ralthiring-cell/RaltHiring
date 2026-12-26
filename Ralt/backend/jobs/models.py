"""Core job listing, skill mapping, screening questions, saved jobs, alerts, and searches."""

from __future__ import annotations

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, F, Q
from django.utils import timezone

from companies.models import Company
from core.models import (
    Department,
    EducationLevel,
    Industry,
    Location,
    Skill,
    SoftDeleteModel,
    TimeStampedModel,
    generate_unique_slug,
)


class Job(SoftDeleteModel):
    """Published or draft job posting with full faceted filter fields and MySQL indexes."""

    class WorkMode(models.TextChoices):
        ONSITE = "onsite", "On-site"
        HYBRID = "hybrid", "Hybrid"
        REMOTE = "remote", "Remote"

    class JobType(models.TextChoices):
        FULL_TIME = "full_time", "Full Time"
        PART_TIME = "part_time", "Part Time"
        CONTRACT = "contract", "Contract"
        INTERNSHIP = "internship", "Internship"
        FREELANCE = "freelance", "Freelance"

    class ExperienceLevel(models.TextChoices):
        FRESHER = "fresher", "Fresher"
        JUNIOR = "junior", "Junior (1–3 yrs)"
        MID = "mid", "Mid-Level (3–6 yrs)"
        SENIOR = "senior", "Senior (6–10 yrs)"
        LEAD = "lead", "Lead / Principal (10+ yrs)"
        EXECUTIVE = "executive", "Executive"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING_REVIEW = "pending_review", "Pending Review"
        NEEDS_CHANGES = "needs_changes", "Needs Changes"
        REJECTED = "rejected", "Rejected"
        PUBLISHED = "published", "Published"
        CLOSED = "closed", "Closed"
        EXPIRED = "expired", "Expired"

    title = models.CharField(max_length=180)
    slug = models.SlugField(max_length=210, unique=True)
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="jobs")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_jobs",
    )
    description = models.TextField()
    requirements = models.TextField(blank=True)
    benefits = models.TextField(blank=True)

    location = models.ForeignKey(Location, on_delete=models.PROTECT, related_name="jobs")
    industry = models.ForeignKey(Industry, on_delete=models.PROTECT, related_name="jobs")
    department = models.ForeignKey(Department, on_delete=models.PROTECT, related_name="jobs")
    education = models.ForeignKey(
        EducationLevel,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="jobs",
    )
    skills = models.ManyToManyField(Skill, through="JobSkill", related_name="jobs", blank=True)

    work_mode = models.CharField(max_length=20, choices=WorkMode.choices, default=WorkMode.HYBRID)
    job_type = models.CharField(max_length=20, choices=JobType.choices, default=JobType.FULL_TIME)
    experience_min = models.PositiveSmallIntegerField(default=0)
    experience_max = models.PositiveSmallIntegerField(default=2)
    experience_level = models.CharField(
        max_length=20, choices=ExperienceLevel.choices, default=ExperienceLevel.JUNIOR
    )

    # Salaries stored in INR Lakhs Per Annum (LPA)
    salary_min_lpa = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    salary_max_lpa = models.DecimalField(
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    hide_salary = models.BooleanField(default=False)

    openings = models.PositiveSmallIntegerField(default=1, validators=[MinValueValidator(1)])
    is_featured = models.BooleanField(default=False)
    is_urgent = models.BooleanField(default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    published_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    views_count = models.PositiveIntegerField(default=0)
    applications_count = models.PositiveIntegerField(default=0)
    saves_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "jobs_job"
        ordering = ["-is_featured", "-published_at", "-created_at"]
        constraints = [
            CheckConstraint(
                condition=Q(experience_max__gte=F("experience_min")),
                name="chk_job_exp_max_gte_min",
            ),
            CheckConstraint(
                condition=Q(salary_min_lpa__isnull=True)
                | Q(salary_max_lpa__isnull=True)
                | Q(salary_max_lpa__gte=F("salary_min_lpa")),
                name="chk_job_sal_max_gte_min",
            ),
            CheckConstraint(
                condition=Q(openings__gte=1),
                name="chk_job_openings_gte_1",
            ),
        ]
        indexes = [
            models.Index(
                fields=["status", "is_deleted", "expires_at", "-published_at"],
                name="idx_job_live_feed",
            ),
            models.Index(
                fields=["status", "is_deleted", "location", "-published_at"],
                name="idx_job_status_loc",
            ),
            models.Index(
                fields=["status", "is_deleted", "industry", "-published_at"],
                name="idx_job_status_ind",
            ),
            models.Index(
                fields=["status", "is_deleted", "department", "-published_at"],
                name="idx_job_status_dept",
            ),
            models.Index(
                fields=["status", "is_deleted", "work_mode", "job_type"],
                name="idx_job_status_mode_type",
            ),
            models.Index(
                fields=["status", "is_deleted", "experience_min", "experience_max"],
                name="idx_job_status_exp",
            ),
            models.Index(
                fields=["status", "is_deleted", "salary_max_lpa", "salary_min_lpa"],
                name="idx_job_status_salary",
            ),
            models.Index(
                fields=["company", "status", "is_deleted", "-published_at"],
                name="idx_job_company_status",
            ),
            models.Index(
                fields=["is_featured", "is_urgent", "status", "-published_at"],
                name="idx_job_featured_urgent",
            ),
            models.Index(fields=["status", "expires_at"], name="idx_job_expiry_sweep"),
        ]

    def clean(self) -> None:
        errors = {}
        if self.experience_max < self.experience_min:
            errors["experience_max"] = "Maximum experience must be >= minimum experience."
        if (
            self.salary_min_lpa is not None
            and self.salary_max_lpa is not None
            and self.salary_max_lpa < self.salary_min_lpa
        ):
            errors["salary_max_lpa"] = "Maximum salary must be >= minimum salary."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(
                self, f"{self.title}-{self.company_id}", max_length=210
            )
        if self.status == self.Status.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    @property
    def salary_display(self) -> str:
        if self.hide_salary or (self.salary_min_lpa is None and self.salary_max_lpa is None):
            return "Not Disclosed"
        if self.salary_min_lpa is not None and self.salary_max_lpa is not None:
            return f"{self.salary_min_lpa:g}–{self.salary_max_lpa:g} LPA"
        if self.salary_min_lpa is not None:
            return f"From {self.salary_min_lpa:g} LPA"
        return f"Up to {self.salary_max_lpa:g} LPA"

    def __str__(self) -> str:
        return f"{self.title} ({self.company.name})"


class JobSkill(TimeStampedModel):
    """Through model connecting jobs to required or preferred skills."""

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="skill_links")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="job_links")
    is_required = models.BooleanField(default=True)

    class Meta:
        db_table = "jobs_job_skill"
        constraints = [models.UniqueConstraint(fields=["job", "skill"], name="uniq_job_skill")]
        indexes = [models.Index(fields=["skill", "job"], name="idx_jobskill_skill_job")]

    def __str__(self) -> str:
        return f"{self.job_id}:{self.skill_id}"


class ScreeningQuestion(TimeStampedModel):
    """Optional employer question asked inside the Apply modal."""

    class QuestionType(models.TextChoices):
        TEXT = "text", "Short Text"
        TEXTAREA = "textarea", "Long Text"
        YES_NO = "yes_no", "Yes / No"
        NUMBER = "number", "Number"
        CHOICE = "choice", "Single Choice"

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="screening_questions")
    question_text = models.CharField(max_length=320)
    question_type = models.CharField(
        max_length=20, choices=QuestionType.choices, default=QuestionType.TEXT
    )
    options = models.JSONField(default=list, blank=True, help_text="Choices for 'choice' type.")
    is_required = models.BooleanField(default=True)
    display_order = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "jobs_screening_question"
        ordering = ["display_order", "id"]

    def __str__(self) -> str:
        return self.question_text[:60]


class SavedJob(TimeStampedModel):
    """Bookmark created by a job seeker."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_jobs"
    )
    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="saved_by_users")

    class Meta:
        db_table = "jobs_saved_job"
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["user", "job"], name="uniq_saved_job")]
        indexes = [models.Index(fields=["user", "-created_at"], name="idx_saved_user_created")]

    def __str__(self) -> str:
        return f"{self.user_id} saved {self.job_id}"


class JobAlert(SoftDeleteModel):
    """Saved search alert delivering instant or daily digest notifications."""

    class Frequency(models.TextChoices):
        INSTANT = "instant", "Instant"
        DAILY = "daily", "Daily Digest"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_alerts"
    )
    name = models.CharField(max_length=120)
    keywords = models.CharField(max_length=200, blank=True)
    filters = models.JSONField(default=dict, blank=True)
    frequency = models.CharField(
        max_length=20, choices=Frequency.choices, default=Frequency.DAILY
    )
    is_active = models.BooleanField(default=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "jobs_job_alert"
        ordering = ["-created_at"]
        indexes = [
            models.Index(
                fields=["is_active", "frequency", "is_deleted"], name="idx_alert_active_freq"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.frequency})"


class SearchHistory(TimeStampedModel):
    """Recent job searches stored for analytics and user suggestions."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="search_history",
    )
    keyword = models.CharField(max_length=200, blank=True)
    location_text = models.CharField(max_length=120, blank=True)
    filters = models.JSONField(default=dict, blank=True)
    results_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "jobs_search_history"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["keyword", "-created_at"], name="idx_search_kw_created"),
        ]

    def __str__(self) -> str:
        return self.keyword or "(all jobs)"
