"""JobSeekerProfile, Education, WorkExperience, and Resume models."""
import os
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone

from core.choices import JobType, NoticePeriod
from core.models import SoftDeleteModel, TimeStampedModel


def resume_upload_path(instance, filename: str) -> str:
    """Generate collision-safe UUID path under resumes/<user_id>/."""
    _, ext = os.path.splitext(os.path.basename(filename or ""))
    user_id = getattr(getattr(instance, "profile", None), "user_id", None) or "unknown"
    return f"resumes/{user_id}/{uuid.uuid4().hex}{ext.lower()}"


def profile_photo_upload_path(instance, filename: str) -> str:
    """Generate collision-safe upload path for candidate profile photos."""
    _, ext = os.path.splitext(os.path.basename(filename or ""))
    now = timezone.now()
    return f"profile_photos/{now:%Y}/{now:%m}/{uuid.uuid4().hex}{ext.lower()}"


class JobSeekerProfile(TimeStampedModel):
    """Extended profile for Job Seekers including preferences and completion score."""

    EXPERIENCE_FRESHER = "fresher"
    EXPERIENCE_EXPERIENCED = "experienced"
    EXPERIENCE_LEVEL_CHOICES = [
        (EXPERIENCE_FRESHER, "Fresher"),
        (EXPERIENCE_EXPERIENCED, "Experienced"),
    ]

    COMPLETION_SECTIONS = (
        ("basic_info", "Basic contact info", 20, "Complete your name, email & mobile", "#basicInfoSection"),
        ("photo", "Profile photo", 10, "Upload a profile photo to gain 10%", "#photoSection"),
        ("headline", "Professional headline", 10, "Add a headline to gain 10%", "#basicInfoSection"),
        ("summary", "About Me summary", 10, "Add a summary to gain 10%", "#basicInfoSection"),
        ("skills", "Skills", 15, "Add key skills to gain 15%", "#skillsSection"),
        ("experience", "Work experience", 15, "Add work experience to gain 15%", "#experienceSection"),
        ("education", "Education", 10, "Add your education to gain 10%", "#educationSection"),
        ("resume", "Resume", 10, "Add a resume to gain 10%", "#resumeSection"),
    )

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="seeker_profile",
    )
    headline = models.CharField(max_length=200, blank=True, default="")
    summary = models.TextField(blank=True, default="")
    current_city = models.CharField(max_length=120, blank=True, default="", db_index=True)
    state = models.CharField(max_length=100, blank=True, default="")
    location = models.CharField(max_length=120, blank=True, default="", db_index=True)
    photo = models.ImageField(upload_to=profile_photo_upload_path, null=True, blank=True)
    experience_level = models.CharField(
        max_length=20,
        choices=EXPERIENCE_LEVEL_CHOICES,
        default=EXPERIENCE_FRESHER,
    )
    total_experience_years = models.DecimalField(max_digits=4, decimal_places=1, default=0)
    current_salary_lpa = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    expected_salary_lpa = models.DecimalField(
        max_digits=6, decimal_places=2, null=True, blank=True
    )
    notice_period = models.CharField(
        max_length=20,
        choices=NoticePeriod.choices,
        default=NoticePeriod.THIRTY_DAYS,
    )
    job_type_preference = models.CharField(
        max_length=20,
        choices=JobType.choices,
        blank=True,
        default="",
    )
    preferred_roles = models.CharField(max_length=255, blank=True, default="")
    preferred_locations = models.CharField(max_length=255, blank=True, default="")
    linkedin_url = models.URLField(max_length=255, blank=True, default="")
    github_url = models.URLField(max_length=255, blank=True, default="")
    portfolio_url = models.URLField(max_length=255, blank=True, default="")
    skills = models.ManyToManyField("jobs.Skill", related_name="seekers", blank=True)
    is_open_to_work = models.BooleanField(default=True)
    profile_completion = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "job_seeker_profiles"

    @property
    def expected_salary(self):
        return self.expected_salary_lpa

    @expected_salary.setter
    def expected_salary(self, value):
        self.expected_salary_lpa = value

    def save(self, *args, **kwargs):
        if self.current_city and not self.location:
            self.location = self.current_city
        elif self.location and not self.current_city:
            self.current_city = self.location
        super().save(*args, **kwargs)

    def get_completion_details(self) -> tuple[int, dict[str, bool], list[dict]]:
        """Compute completion percentage, section flags, and actionable missing hints."""
        from jobs.models import Skill

        user = self.user
        display_name = (user.full_name or f"{user.first_name} {user.last_name}").strip()
        mobile = (user.mobile or user.phone or "").strip()

        status_map = {
            "basic_info": bool(display_name and user.email and mobile),
            "photo": bool(self.photo),
            "headline": bool((self.headline or "").strip()),
            "summary": bool((self.summary or "").strip()),
            "skills": Skill.objects.filter(seekers=self).exists(),
            "experience": WorkExperience.objects.filter(profile=self).exists(),
            "education": Education.objects.filter(profile=self).exists(),
            "resume": Resume.objects.filter(profile=self).exists(),
        }

        score = 0
        missing: list[dict] = []
        for key, label, weight, hint, anchor in self.COMPLETION_SECTIONS:
            if status_map[key]:
                score += weight
            else:
                missing.append(
                    {
                        "key": key,
                        "label": label,
                        "weight": weight,
                        "hint": hint,
                        "anchor": anchor,
                    }
                )
        return min(100, score), status_map, missing

    def calculate_completion(self) -> int:
        score, _, _ = self.get_completion_details()
        return score

    def get_missing_sections(self) -> list[dict]:
        _, _, missing = self.get_completion_details()
        return missing

    def recalculate_completion(self, save: bool = True) -> int:
        score = self.calculate_completion()
        if save and self.profile_completion != score:
            self.profile_completion = score
            JobSeekerProfile.objects.filter(pk=self.pk).update(
                profile_completion=score,
                updated_at=timezone.now(),
            )
        else:
            self.profile_completion = score
        return score

    def __str__(self) -> str:
        return f"Profile<{self.user.email}>"


class Education(TimeStampedModel):
    """Academic qualification entry for a job seeker."""

    profile = models.ForeignKey(
        JobSeekerProfile,
        on_delete=models.CASCADE,
        related_name="educations",
    )
    degree = models.CharField(max_length=120)
    field_of_study = models.CharField(max_length=120, blank=True, default="")
    institution = models.CharField(max_length=180)
    start_year = models.PositiveSmallIntegerField()
    end_year = models.PositiveSmallIntegerField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    grade = models.CharField(max_length=40, blank=True, default="")

    class Meta:
        db_table = "education"
        ordering = ["-start_year", "-id"]

    def __str__(self) -> str:
        return f"{self.degree} @ {self.institution}"


class WorkExperience(TimeStampedModel):
    """Employment history entry for a job seeker."""

    profile = models.ForeignKey(
        JobSeekerProfile,
        on_delete=models.CASCADE,
        related_name="experiences",
    )
    job_title = models.CharField(max_length=150)
    company_name = models.CharField(max_length=150)
    location = models.CharField(max_length=120, blank=True, default="")
    start_date = models.DateField()
    end_date = models.DateField(null=True, blank=True)
    is_current = models.BooleanField(default=False)
    description = models.TextField(blank=True, default="")

    class Meta:
        db_table = "work_experience"
        ordering = ["-start_date", "-id"]

    def __str__(self) -> str:
        return f"{self.job_title} @ {self.company_name}"


class Resume(TimeStampedModel):
    """Single uploaded PDF/DOC/DOCX resume per job seeker."""

    profile = models.OneToOneField(
        JobSeekerProfile,
        on_delete=models.CASCADE,
        related_name="resume",
    )
    title = models.CharField(max_length=100)
    file = models.FileField(upload_to=resume_upload_path)
    original_filename = models.CharField(max_length=255)
    file_size = models.PositiveIntegerField()
    mime_type = models.CharField(max_length=120)

    class Meta:
        db_table = "resumes"
        ordering = ["-created_at"]

    @property
    def file_extension(self) -> str:
        _, ext = os.path.splitext(self.original_filename or self.file.name or "")
        return ext.lower().lstrip(".")

    def __str__(self) -> str:
        return f"{self.title} ({self.original_filename})"
