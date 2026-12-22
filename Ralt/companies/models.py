"""Company, EmployerProfile, and CompanyReview models."""
import os
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils import timezone
from rest_framework import serializers as drf_serializers

from core.choices import ApprovalStatus, CompanySizeChoices, CompanyVerificationStatus
from core.models import SoftDeleteModel, TimeStampedModel
from core.validators import (
    INDIAN_PHONE_REGEX,
    validate_company_linkedin_url,
    validate_company_website,
    validate_email_address,
)


def company_logo_upload_path(instance, filename: str) -> str:
    """Collision-safe UUID upload path for company logos."""
    _, ext = os.path.splitext(os.path.basename(filename or ""))
    now = timezone.now()
    return f"company_logos/{now:%Y}/{now:%m}/{uuid.uuid4().hex}{ext.lower() or '.png'}"


def employer_photo_upload_path(instance, filename: str) -> str:
    """Collision-safe UUID upload path for employer user avatars."""
    _, ext = os.path.splitext(os.path.basename(filename or ""))
    now = timezone.now()
    return f"employer_photos/{now:%Y}/{now:%m}/{uuid.uuid4().hex}{ext.lower() or '.png'}"


_VALID_COMPANY_SIZES = set(CompanySizeChoices.values) | {
    "50-200",
    "200-500",
    "500-1,000",
    "1-50",
    "1,000-5,000",
    "10,000+",
}


class Company(SoftDeleteModel):
    """Employer organization listed on RaltHiring."""

    COMPLETION_SECTIONS = (
        ("signup_basics", "Signup basics", 20, "Complete your name, email, mobile, designation & company name"),
        ("logo", "Company logo", 10, "Add a company logo to gain 10%"),
        ("website", "Company website", 10, "Add your official website URL to gain 10%"),
        ("industry", "Industry", 5, "Select your industry to gain 5%"),
        ("company_size", "Company size", 5, "Select your company size to gain 5%"),
        ("about", "About company", 15, "Write an About Company overview (min 50 chars) to gain 15%"),
        ("headquarters", "Headquarters / Address", 10, "Add headquarters or office address to gain 10%"),
        ("linkedin_url", "LinkedIn page", 5, "Link your LinkedIn company page to gain 5%"),
        ("contact_email", "Contact email", 5, "Add a public contact email to gain 5%"),
        ("verified_email", "Verified email", 5, "Verify your account email address to gain 5%"),
        ("first_job", "First job posted", 10, "Post your first job opening to gain 10%"),
    )

    name = models.CharField(max_length=150, unique=True)
    slug = models.SlugField(max_length=190, unique=True)
    logo = models.ImageField(upload_to=company_logo_upload_path, null=True, blank=True)
    logo_url = models.URLField(max_length=500, blank=True, default="")
    website = models.URLField(max_length=255, blank=True, default="")
    industry = models.CharField(max_length=100, blank=True, default="", db_index=True)
    company_size = models.CharField(max_length=40, blank=True, default="")
    founded_year = models.PositiveSmallIntegerField(null=True, blank=True)
    about = models.TextField(blank=True, default="")
    description = models.TextField(blank=True, default="")
    headquarters = models.CharField(max_length=120, blank=True, default="", db_index=True)
    city = models.CharField(max_length=100, blank=True, default="")
    state = models.CharField(max_length=100, blank=True, default="")
    address = models.CharField(max_length=255, blank=True, default="")
    linkedin_url = models.URLField(max_length=255, blank=True, default="")
    contact_email = models.EmailField(max_length=255, blank=True, default="")
    contact_phone = models.CharField(max_length=15, blank=True, default="")
    gstin = models.CharField(max_length=15, blank=True, default="")

    approval_status = models.CharField(
        max_length=20,
        choices=ApprovalStatus.choices,
        default=ApprovalStatus.APPROVED,
        db_index=True,
    )
    is_verified = models.BooleanField(default=False, db_index=True)
    verification_status = models.CharField(
        max_length=20,
        choices=CompanyVerificationStatus.choices,
        default=CompanyVerificationStatus.PENDING,
        db_index=True,
    )
    profile_completion = models.PositiveSmallIntegerField(default=0)

    # Plan / Subscription quota fields
    plan_name = models.CharField(max_length=40, default="Free")
    job_limit = models.PositiveIntegerField(default=3)
    plan_expires_at = models.DateTimeField(null=True, blank=True)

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

    def save(self, *args, **kwargs):
        if self.about and not self.description:
            self.description = self.about
        elif self.description and not self.about:
            self.about = self.description
        if self.is_verified and self.verification_status == CompanyVerificationStatus.PENDING:
            self.verification_status = CompanyVerificationStatus.VERIFIED
        elif not self.is_verified and self.verification_status == CompanyVerificationStatus.VERIFIED:
            self.verification_status = CompanyVerificationStatus.PENDING
        super().save(*args, **kwargs)

    @property
    def display_logo_url(self) -> str:
        if self.logo:
            return self.logo.url
        return self.logo_url or ""

    @staticmethod
    def _is_valid_url(validator_fn, value: str) -> bool:
        if not (value or "").strip():
            return False
        try:
            validator_fn(value)
            return True
        except drf_serializers.ValidationError:
            return False

    def get_completion_details(self) -> tuple[int, dict[str, bool], list[dict]]:
        """Compute completion % from validated non-empty fields + missing items checklist."""
        employers = list(self.employers.select_related("user").all())

        def _valid_signup_basics() -> bool:
            if len((self.name or "").strip()) < 2:
                return False
            for emp in employers:
                u = emp.user
                u_name = (u.full_name or f"{u.first_name} {u.last_name}").strip()
                u_mobile = (u.mobile or u.phone or "").strip()
                if (
                    len(u_name) >= 2
                    and bool((u.email or "").strip())
                    and bool(INDIAN_PHONE_REGEX.fullmatch(u_mobile))
                    and len((emp.designation or "").strip()) >= 2
                ):
                    return True
            return False

        about_text = (self.about or self.description or "").strip()
        about_alpha = sum(1 for ch in about_text if ch.isalpha())
        hq_ok = (
            len((self.headquarters or "").strip()) >= 2
            or len((self.address or "").strip()) >= 5
            or len((self.city or "").strip()) >= 2
        )
        contact_email_ok = self._is_valid_url(validate_email_address, self.contact_email)
        website_ok = self._is_valid_url(validate_company_website, self.website)
        linkedin_ok = self._is_valid_url(validate_company_linkedin_url, self.linkedin_url)

        status_map = {
            "signup_basics": _valid_signup_basics(),
            "logo": bool(self.logo or (self.logo_url or "").strip()),
            "website": website_ok,
            "industry": len((self.industry or "").strip()) >= 2,
            "company_size": (self.company_size or "").strip() in _VALID_COMPANY_SIZES,
            "about": len(about_text) >= 50 and about_alpha >= 10,
            "headquarters": hq_ok,
            "linkedin_url": linkedin_ok,
            "contact_email": contact_email_ok,
            "verified_email": any(emp.user.is_email_verified for emp in employers),
            "first_job": self.jobs.filter(is_deleted=False).exists(),
        }

        score = 0
        missing: list[dict] = []
        for key, label, weight, hint in self.COMPLETION_SECTIONS:
            if status_map[key]:
                score += weight
            else:
                missing.append(
                    {
                        "key": key,
                        "label": label,
                        "weight": weight,
                        "hint": hint,
                    }
                )
        return min(100, score), status_map, missing

    def calculate_completion(self) -> int:
        score, _, _ = self.get_completion_details()
        return score

    def recalculate_completion(self, save: bool = True) -> int:
        score = self.calculate_completion()
        if save and self.profile_completion != score:
            self.profile_completion = score
            Company.all_objects.filter(pk=self.pk).update(
                profile_completion=score,
                updated_at=timezone.now(),
            )
        else:
            self.profile_completion = score
        return score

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
    designation = models.CharField(max_length=100, blank=True, default="")
    department = models.CharField(max_length=100, blank=True, default="")
    photo = models.ImageField(upload_to=employer_photo_upload_path, null=True, blank=True)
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
