"""Company, EmployerProfile, and CompanyReview models."""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from core.choices import ApprovalStatus
from core.models import SoftDeleteModel, TimeStampedModel


class Company(SoftDeleteModel):
    """Employer organization listed on RaltHiring."""

    name = models.CharField(max_length=150, unique=True)
    slug = models.SlugField(max_length=190, unique=True)
    industry = models.CharField(max_length=100, db_index=True)
    company_size = models.CharField(max_length=40, default="50-200")
    headquarters = models.CharField(max_length=120, db_index=True)
    website = models.URLField(max_length=255, blank=True, default="")
    logo_url = models.URLField(max_length=500, blank=True, default="")
    description = models.TextField(blank=True, default="")
    founded_year = models.PositiveSmallIntegerField(null=True, blank=True)
    approval_status = models.CharField(
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.APPROVED,
        db_index=True,
    )
    is_verified = models.BooleanField(default=False, db_index=True)

    class Meta:
        db_table = "companies"
        verbose_name_plural = "companies"
        ordering = ["name"]
        indexes = [
            models.Index(
                fields=["approval_status", "industry"],
                name="idx_company_status_ind",
            ),
        ]

    def __str__(self) -> str:
        return self.name


class EmployerProfile(TimeStampedModel):
    """Recruiter/Employer profile linked to a User and a Company."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="employer_profile",
    )
    company = models.ForeignKey(
        Company,
        on_delete=models.PROTECT,
        related_name="employers",
    )
    designation = models.CharField(max_length=100)
    department = models.CharField(max_length=100, blank=True, default="")
    is_primary_contact = models.BooleanField(default=True)

    class Meta:
        db_table = "employer_profiles"

    def __str__(self) -> str:
        return f"{self.user.email} @ {self.company.name}"


class CompanyReview(SoftDeleteModel):
    """Candidate/employee review and rating for a company."""

    EMPLOYMENT_CURRENT = "current"
    EMPLOYMENT_FORMER = "former"
    EMPLOYMENT_CHOICES = [
        (EMPLOYMENT_CURRENT, "Current Employee"),
        (EMPLOYMENT_FORMER, "Former Employee"),
    ]

    company = models.ForeignKey(
        Company,
        on_delete=models.CASCADE,
        related_name="reviews",
    )
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="company_reviews",
    )
    rating = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(1), MaxValueValidator(5)]
    )
    title = models.CharField(max_length=150)
    pros = models.TextField()
    cons = models.TextField(blank=True, default="")
    job_title = models.CharField(max_length=100, blank=True, default="")
    employment_status = models.CharField(
        max_length=20,
        choices=EMPLOYMENT_CHOICES,
        default=EMPLOYMENT_CURRENT,
    )
    is_anonymous = models.BooleanField(default=False)
    is_approved = models.BooleanField(default=True, db_index=True)

    class Meta:
        db_table = "company_reviews"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["company", "reviewer"],
                name="uq_company_review_user",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.company.name} ({self.rating}/5) by {self.reviewer_id}"
