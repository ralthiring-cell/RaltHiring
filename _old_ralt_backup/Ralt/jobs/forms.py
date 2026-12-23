"""Django Forms with strict validation for Employer Job Posting & Editing."""
from datetime import datetime, time as dt_time

from django import forms
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone

from core.choices import Currency, JobType, WorkMode
from core.sanitization import sanitize_multiline_text, sanitize_plain_text

from .models import Job, JobCategory


class EmployerJobForm(forms.ModelForm):
    """Form used by employers to create or edit job postings."""

    skills_input = forms.CharField(max_length=1200, required=True)
    expires_date = forms.DateField(required=True)

    class Meta:
        model = Job
        fields = (
            "title",
            "category",
            "department",
            "job_type",
            "work_mode",
            "openings",
            "location",
            "experience_min",
            "experience_max",
            "salary_min",
            "salary_max",
            "currency",
            "education_requirement",
            "description",
            "responsibilities",
            "qualifications",
            "is_featured",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].queryset = JobCategory.objects.filter(is_active=True).order_by("name")
        if not self.is_bound:
            if self.instance and self.instance.pk:
                self.fields["skills_input"].initial = ", ".join(
                    self.instance.skills.values_list("name", flat=True)
                )
                if self.instance.expires_at:
                    self.fields["expires_date"].initial = timezone.localtime(
                        self.instance.expires_at
                    ).date()
            else:
                self.fields["expires_date"].initial = (
                    timezone.localdate() + timezone.timedelta(days=30)
                )

    def clean_title(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("title", ""))
        if len(cleaned) < 5 or len(cleaned) > 150:
            raise DjangoValidationError("Job title must be between 5 and 150 characters.")
        return cleaned

    def clean_description(self) -> str:
        cleaned = sanitize_multiline_text(self.cleaned_data.get("description", ""))
        if len(cleaned) < 50 or len(cleaned) > 5000:
            raise DjangoValidationError(
                "Job description must be between 50 and 5000 characters."
            )
        return cleaned

    def clean_responsibilities(self) -> str:
        return sanitize_multiline_text(self.cleaned_data.get("responsibilities", ""))[:5000]

    def clean_qualifications(self) -> str:
        return sanitize_multiline_text(self.cleaned_data.get("qualifications", ""))[:5000]

    def clean_location(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("location", ""))
        if len(cleaned) < 2 or len(cleaned) > 120:
            raise DjangoValidationError("Location must be between 2 and 120 characters.")
        return cleaned

    def clean_department(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("department", ""))[:100]

    def clean_education_requirement(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("education_requirement", ""))[:100]

    def clean_openings(self) -> int:
        openings = self.cleaned_data.get("openings") or 0
        if openings < 1:
            raise DjangoValidationError("Openings must be at least 1.")
        return openings

    def clean_skills_input(self) -> list[str]:
        raw = self.cleaned_data.get("skills_input", "") or ""
        skills: list[str] = []
        seen: set[str] = set()
        for item in raw.split(","):
            s = sanitize_plain_text(item)[:80]
            if s and s.lower() not in seen:
                seen.add(s.lower())
                skills.append(s)
        if not skills:
            raise DjangoValidationError("Please enter at least one required skill.")
        if len(skills) > 30:
            raise DjangoValidationError("You can add a maximum of 30 skills.")
        return skills

    def clean_expires_date(self):
        d = self.cleaned_data.get("expires_date")
        if d is None:
            raise DjangoValidationError("Application deadline is required.")
        dt = timezone.make_aware(datetime.combine(d, dt_time(23, 59, 59)))
        if dt <= timezone.now():
            raise DjangoValidationError("Application deadline must be in the future.")
        return dt

    def clean(self):
        cleaned = super().clean()
        exp_min = cleaned.get("experience_min")
        exp_max = cleaned.get("experience_max")
        if exp_min is not None and exp_max is not None:
            if exp_min > exp_max:
                self.add_error("experience_max", "Maximum experience must be >= minimum experience.")
            if exp_max > 50:
                self.add_error("experience_max", "Maximum experience cannot exceed 50 years.")

        sal_min = cleaned.get("salary_min")
        sal_max = cleaned.get("salary_max")
        if sal_min is not None and sal_max is not None:
            if sal_min < 0 or sal_max < 0:
                self.add_error("salary_min", "Salary values cannot be negative.")
            elif sal_min > sal_max:
                self.add_error("salary_max", "Maximum salary must be >= minimum salary.")
        return cleaned
