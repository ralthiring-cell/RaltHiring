"""Pre-aggregated dashboard KPIs, job view events, and popular search statistics."""

from __future__ import annotations

from django.conf import settings
from django.db import models

from companies.models import Company
from core.models import TimeStampedModel
from jobs.models import Job


class DailyMetricSnapshot(TimeStampedModel):
    """Daily rollup powering fast Admin & Recruiter dashboard time-series charts."""

    class Scope(models.TextChoices):
        PLATFORM = "platform", "Platform-wide"
        COMPANY = "company", "Company-scoped"

    metric_date = models.DateField(db_index=True)
    scope = models.CharField(max_length=20, choices=Scope.choices, default=Scope.PLATFORM)
    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="daily_metrics",
    )
    # Non-null key so MySQL UNIQUE treats platform (company=NULL) rows strictly uniquely.
    scope_key = models.CharField(max_length=40, default="platform", editable=False)
    new_signups = models.PositiveIntegerField(default=0)
    jobs_published = models.PositiveIntegerField(default=0)
    applications_count = models.PositiveIntegerField(default=0)
    shortlisted_count = models.PositiveIntegerField(default=0)
    interviews_count = models.PositiveIntegerField(default=0)
    offers_count = models.PositiveIntegerField(default=0)
    job_views_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "analytics_daily_metric"
        ordering = ["-metric_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["metric_date", "scope", "scope_key"],
                name="uniq_daily_metric_date_scope_key",
            )
        ]

    def save(self, *args, **kwargs) -> None:
        self.scope_key = f"company:{self.company_id}" if self.company_id else "platform"
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        target = self.company.name if self.company_id else "Platform"
        return f"{self.metric_date} [{target}]"


class JobViewEvent(TimeStampedModel):
    """Append-only job view attribution event for trending & conversion analytics."""

    job = models.ForeignKey(Job, on_delete=models.CASCADE, related_name="view_events")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="job_view_events",
    )
    session_key = models.CharField(max_length=64, blank=True)
    ip_hash = models.CharField(max_length=64, blank=True, help_text="SHA-256 salted IP hash.")
    referrer = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "analytics_job_view_event"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["job", "-created_at"], name="idx_view_event_job_created"),
        ]

    def __str__(self) -> str:
        return f"View job={self.job_id}"


class PopularSearchStat(TimeStampedModel):
    """Aggregated keyword popularity powering chips below the search bar."""

    keyword = models.CharField(max_length=120, unique=True)
    search_count = models.PositiveIntegerField(default=1)
    last_searched_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "analytics_popular_search"
        ordering = ["-search_count", "-last_searched_at"]
        indexes = [
            models.Index(
                fields=["-search_count", "-last_searched_at"], name="idx_pop_search_rank"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.keyword} ({self.search_count})"
