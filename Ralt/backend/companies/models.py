"""Company profile, recruiter ownership link, and moderated company reviews."""

from __future__ import annotations

import uuid
from pathlib import Path

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import CheckConstraint, Q

from core.models import Industry, Location, SoftDeleteModel, TimeStampedModel, generate_unique_slug


def company_logo_path(instance: Company, filename: str) -> str:
    ext = Path(filename).suffix.lower()[:10]
    return f"company_logos/{uuid.uuid4().hex}{ext}"


class Company(SoftDeleteModel):
    """Employer organization profile."""

    class CompanySize(models.TextChoices):
        STARTUP = "1-50", "1–50 employees"
        SMALL = "51-200", "51–200 employees"
        MID = "201-1000", "201–1,000 employees"
        LARGE = "1001-5000", "1,001–5,000 employees"
        ENTERPRISE = "5001+", "5,001+ employees"

    class VerificationLevel(models.TextChoices):
        UNVERIFIED = "unverified", "Unverified"
        DOMAIN_VERIFIED = "domain_verified", "Domain Verified"
        KYC_VERIFIED = "kyc_verified", "KYC Verified"
        TRUSTED = "trusted", "Trusted Employer"

    name = models.CharField(max_length=160)
    slug = models.SlugField(max_length=180, unique=True)
    tagline = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    logo = models.ImageField(upload_to=company_logo_path, blank=True, null=True)
    logo_url = models.URLField(max_length=500, blank=True)
    website = models.URLField(max_length=300, blank=True)
    industry = models.ForeignKey(
        Industry,
        on_delete=models.PROTECT,
        related_name="companies",
    )
    hq_location = models.ForeignKey(
        Location,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="hq_companies",
    )
    company_size = models.CharField(
        max_length=20, choices=CompanySize.choices, default=CompanySize.MID
    )
    founded_year = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        validators=[MinValueValidator(1800), MaxValueValidator(2030)],
    )
    is_verified = models.BooleanField(default=False)
    verified_at = models.DateTimeField(null=True, blank=True)
    verified_expires_at = models.DateTimeField(null=True, blank=True)
    verification_level = models.CharField(
        max_length=24,
        choices=VerificationLevel.choices,
        default=VerificationLevel.UNVERIFIED,
    )
    is_suspended = models.BooleanField(default=False)
    avg_rating = models.DecimalField(max_digits=3, decimal_places=2, default=0)
    reviews_count = models.PositiveIntegerField(default=0)
    active_jobs_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "companies_company"
        ordering = ["-is_verified", "name"]
        verbose_name_plural = "companies"
        indexes = [
            models.Index(
                fields=["industry", "is_verified", "is_deleted"], name="idx_company_ind_ver_del"
            ),
            models.Index(fields=["hq_location", "is_deleted"], name="idx_company_hq_del"),
        ]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(self, self.name, max_length=180)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class RecruiterProfile(TimeStampedModel):
    """Links a recruiter account strictly to one company (tenant isolation)."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recruiter_profile",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.PROTECT,
        related_name="recruiters",
    )
    designation = models.CharField(max_length=120, blank=True, default="Talent Acquisition")
    is_company_admin = models.BooleanField(default=False)

    class Meta:
        db_table = "companies_recruiter_profile"

    def __str__(self) -> str:
        return f"{self.user_id} -> {self.company.name}"


class CompanyReview(SoftDeleteModel):
    """Moderated employee/candidate review and rating for a company."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending Moderation"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"

    company = models.ForeignKey(Company, on_delete=models.CASCADE, related_name="reviews")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="company_reviews",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    title = models.CharField(max_length=160)
    pros = models.TextField(max_length=1500)
    cons = models.TextField(max_length=1500)
    employment_role = models.CharField(max_length=120, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="moderated_reviews",
    )
    moderated_at = models.DateTimeField(null=True, blank=True)
    moderation_note = models.CharField(max_length=255, blank=True)

    class Meta:
        db_table = "companies_company_review"
        ordering = ["-created_at"]
        constraints = [
            CheckConstraint(
                condition=Q(rating__gte=1) & Q(rating__lte=5),
                name="chk_company_review_rating_1_5",
            ),
            models.UniqueConstraint(
                fields=["company", "author"], name="uniq_company_review_per_author"
            ),
        ]
        indexes = [
            models.Index(
                fields=["company", "status", "-created_at"], name="idx_review_company_status"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.company.name} ({self.rating}/5)"
