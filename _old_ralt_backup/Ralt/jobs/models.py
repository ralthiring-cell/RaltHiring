"""Job, JobCategory, Skill, JobSkill, SavedJob, SearchHistory, and JobAlert models."""
from django.conf import settings
from django.db import models
from django.utils import timezone

from core.choices import AlertFrequency, Currency, JobStatus, JobType, WorkMode
from core.models import SoftDeleteModel, TimeStampedModel


class Skill(TimeStampedModel):
    """Normalized skill tag used by jobs and candidate profiles."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True)

    class Meta:
        db_table = "skills"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class JobCategory(TimeStampedModel):
    """Top-level job domain category shown on the homepage."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    icon = models.CharField(max_length=60, blank=True, default="bi-briefcase-fill")
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "job_categories"
        verbose_name_plural = "job categories"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Job(SoftDeleteModel):
    """Job posting with salary/experience bounds, status lifecycle, and search indexes."""

    title = models.CharField(max_length=150, db_index=True)
    slug = models.SlugField(max_length=190, unique=True)
    description = models.TextField()
    responsibilities = models.TextField(blank=True, default="")
    qualifications = models.TextField(blank=True, default="")

    company = models.ForeignKey(
        "companies.Company",
        on_delete=models.CASCADE,
        related_name="jobs",
    )
    posted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="posted_jobs",
    )
    category = models.ForeignKey(
        JobCategory,
        on_delete=models.PROTECT,
        related_name="jobs",
    )

    department = models.CharField(max_length=100, blank=True, default="", db_index=True)
    education_requirement = models.CharField(max_length=100, blank=True, default="")
    location = models.CharField(max_length=120, db_index=True)
    job_type = models.CharField(
        max_length=20,
        choices=JobType.choices,
        default=JobType.FULL_TIME,
        db_index=True,
    )
    work_mode = models.CharField(
        max_length=20,
        choices=WorkMode.choices,
        default=WorkMode.ON_SITE,
        db_index=True,
    )

    experience_min = models.PositiveSmallIntegerField(default=0)
    experience_max = models.PositiveSmallIntegerField(default=0)
    salary_min = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    salary_max = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    currency = models.CharField(
        max_length=10,
        choices=Currency.choices,
        default=Currency.INR,
    )
    openings = models.PositiveSmallIntegerField(default=1)

    skills = models.ManyToManyField(
        Skill,
        through="JobSkill",
        related_name="jobs",
    )

    status = models.CharField(
        max_length=20,
        choices=JobStatus.choices,
        default=JobStatus.ACTIVE,
        db_index=True,
    )
    is_featured = models.BooleanField(default=False, db_index=True)
    is_approved = models.BooleanField(default=True, db_index=True)
    views_count = models.PositiveIntegerField(default=0)
    applications_count = models.PositiveIntegerField(default=0)
    posted_at = models.DateTimeField(default=timezone.now, db_index=True)
    expires_at = models.DateTimeField(db_index=True)

    class Meta:
        db_table = "jobs"
        ordering = ["-is_featured", "-posted_at"]
        indexes = [
            models.Index(
                fields=["status", "posted_at"],
                name="idx_jobs_status_posted_at",
            ),
            models.Index(
                fields=["status", "is_approved", "-posted_at"],
                name="idx_jobs_active_posted",
            ),
            models.Index(
                fields=["category", "status", "location"],
                name="idx_jobs_cat_status_loc",
            ),
            models.Index(fields=["company", "status"], name="idx_jobs_company_status"),
            models.Index(
                fields=["is_featured", "status", "-posted_at"],
                name="idx_jobs_featured_posted",
            ),
            models.Index(
                fields=["experience_min", "experience_max"],
                name="idx_jobs_exp_range",
            ),
            models.Index(
                fields=["salary_min", "salary_max"],
                name="idx_jobs_sal_range",
            ),
            models.Index(
                fields=["job_type", "work_mode", "status"],
                name="idx_jobs_type_mode_status",
            ),
        ]

    @property
    def is_accepting_applications(self) -> bool:
        return (
            not self.is_deleted
            and self.status == JobStatus.ACTIVE
            and self.is_approved
            and self.expires_at > timezone.now()
        )

    def __str__(self) -> str:
        return f"{self.title} @ {self.company.name}"


class JobSkill(models.Model):
    """Explicit M2M junction table between Job and Skill."""

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="job_skills")
    skill = models.ForeignKey(Skill, on_delete=models.CASCADE, related_name="skill_jobs")
    is_required = models.BooleanField(default=True)

    class Meta:
        db_table = "job_skills"
        constraints = [
            models.UniqueConstraint(fields=["job", "skill"], name="uq_job_skill"),
        ]


class SavedJob(models.Model):
    """Bookmarked job for a Job Seeker."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="saved_jobs",
    )
    job = models.ForeignKey(
        Job,
        on_delete=models.CASCADE,
        related_name="saved_by",
    )
    saved_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "saved_jobs"
        ordering = ["-saved_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "job"], name="uq_saved_job_user"),
        ]


class SearchHistory(models.Model):
    """Audit/analytics table recording job search queries for popular search chips."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="search_history",
    )
    keyword = models.CharField(max_length=150, db_index=True)
    location = models.CharField(max_length=120, blank=True, default="")
    filters = models.JSONField(default=dict, blank=True)
    results_count = models.PositiveIntegerField(default=0)
    searched_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "search_history"
        ordering = ["-searched_at"]
        indexes = [
            models.Index(fields=["keyword", "-searched_at"], name="idx_search_kw_date"),
        ]


class JobAlert(SoftDeleteModel):
    """Saved search criteria triggering periodic email digests via Celery."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="job_alerts",
    )
    name = models.CharField(max_length=120)
    keyword = models.CharField(max_length=150, blank=True, default="")
    location = models.CharField(max_length=120, blank=True, default="")
    category = models.ForeignKey(
        JobCategory,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="job_alerts",
    )
    job_type = models.CharField(
        max_length=20,
        choices=JobType.choices,
        blank=True,
        default="",
    )
    experience_min = models.PositiveSmallIntegerField(null=True, blank=True)
    salary_min = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    frequency = models.CharField(
        max_length=20,
        choices=AlertFrequency.choices,
        default=AlertFrequency.DAILY,
    )
    is_active = models.BooleanField(default=True, db_index=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "job_alerts"
        ordering = ["-created_at"]
