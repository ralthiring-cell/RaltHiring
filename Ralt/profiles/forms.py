"""Django Forms with strict server-side validation for Candidate Profile editing."""
from django import forms
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils import timezone
from rest_framework import serializers

from accounts.models import User
from core.choices import JobType, NoticePeriod
from core.sanitization import sanitize_multiline_text, sanitize_plain_text
from core.validators import (
    validate_indian_phone,
    validate_linkedin_url,
    validate_person_name,
    validate_profile_photo,
    validate_resume_file,
)

from .models import Education, JobSeekerProfile, WorkExperience


def _drf_to_django_error(func, *args, **kwargs):
    try:
        return func(*args, **kwargs)
    except serializers.ValidationError as exc:
        msgs = exc.detail if isinstance(exc.detail, list) else [str(exc.detail)]
        raise DjangoValidationError(msgs)


class CandidateProfileEditForm(forms.ModelForm):
    """Edit form combining User basic info + JobSeekerProfile + skills + photo."""

    full_name = forms.CharField(max_length=50, required=True)
    mobile = forms.CharField(max_length=15, required=True)
    skills_input = forms.CharField(required=False, max_length=1200)
    photo = forms.ImageField(required=False)

    class Meta:
        model = JobSeekerProfile
        fields = (
            "headline",
            "summary",
            "current_city",
            "state",
            "experience_level",
            "total_experience_years",
            "expected_salary_lpa",
            "notice_period",
            "job_type_preference",
            "preferred_roles",
            "preferred_locations",
            "linkedin_url",
            "github_url",
            "portfolio_url",
            "is_open_to_work",
            "photo",
        )

    def __init__(self, *args, user: User, **kwargs):
        self.user = user
        super().__init__(*args, **kwargs)
        if not self.is_bound:
            self.fields["full_name"].initial = (
                user.full_name or f"{user.first_name} {user.last_name}".strip()
            )
            self.fields["mobile"].initial = user.mobile or user.phone or ""
            if self.instance and self.instance.pk:
                self.fields["skills_input"].initial = ", ".join(
                    self.instance.skills.values_list("name", flat=True)
                )

    def clean_full_name(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("full_name", ""))
        return _drf_to_django_error(
            validate_person_name, cleaned, field_label="Full name", allow_dots=False
        )

    def clean_mobile(self) -> str:
        cleaned = _drf_to_django_error(
            validate_indian_phone, self.cleaned_data.get("mobile", "")
        )
        if (
            User.all_objects.filter(Q(mobile=cleaned) | Q(phone=cleaned))
            .exclude(pk=self.user.pk)
            .exists()
        ):
            raise DjangoValidationError("This mobile number is already registered to another account.")
        return cleaned

    def clean_headline(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("headline", ""))
        if len(cleaned) > 100:
            raise DjangoValidationError("Headline must not exceed 100 characters.")
        return cleaned

    def clean_summary(self) -> str:
        cleaned = sanitize_multiline_text(self.cleaned_data.get("summary", ""))
        if cleaned and (len(cleaned) < 20 or len(cleaned) > 1000):
            raise DjangoValidationError(
                "Summary must be between 20 and 1000 characters when provided."
            )
        return cleaned

    def clean_current_city(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("current_city", ""))[:120]

    def clean_state(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("state", ""))[:100]

    def clean_total_experience_years(self):
        val = self.cleaned_data.get("total_experience_years")
        if val is None:
            return 0
        if val < 0 or val > 50:
            raise DjangoValidationError("Total experience must be between 0 and 50 years.")
        return val

    def clean_expected_salary_lpa(self):
        val = self.cleaned_data.get("expected_salary_lpa")
        if val is not None and val < 0:
            raise DjangoValidationError("Expected salary cannot be negative.")
        return val

    def clean_preferred_roles(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("preferred_roles", ""))[:255]

    def clean_preferred_locations(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("preferred_locations", ""))[:255]

    def clean_linkedin_url(self) -> str:
        return _drf_to_django_error(
            validate_linkedin_url, self.cleaned_data.get("linkedin_url", "")
        )

    def clean_photo(self):
        photo = self.cleaned_data.get("photo")
        if photo and hasattr(photo, "size"):
            return _drf_to_django_error(validate_profile_photo, photo)
        return photo

    def clean_skills_input(self) -> list[str]:
        raw = self.cleaned_data.get("skills_input", "") or ""
        skills: list[str] = []
        seen: set[str] = set()
        for item in raw.split(","):
            s = sanitize_plain_text(item)[:80]
            if s and s.lower() not in seen:
                seen.add(s.lower())
                skills.append(s)
        if len(skills) > 30:
            raise DjangoValidationError("You can add a maximum of 30 skills.")
        return skills


class EducationForm(forms.ModelForm):
    class Meta:
        model = Education
        fields = (
            "degree",
            "field_of_study",
            "institution",
            "start_year",
            "end_year",
            "is_current",
            "grade",
        )

    def clean_degree(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("degree", ""))
        if len(cleaned) < 2:
            raise DjangoValidationError("Degree must be at least 2 characters.")
        return cleaned[:120]

    def clean_field_of_study(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("field_of_study", ""))[:120]

    def clean_institution(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("institution", ""))
        if len(cleaned) < 2:
            raise DjangoValidationError("Institution name is required.")
        return cleaned[:180]

    def clean_grade(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("grade", ""))[:40]

    def clean_start_year(self) -> int:
        year = self.cleaned_data["start_year"]
        max_year = timezone.now().year + 1
        if year < 1950 or year > max_year:
            raise DjangoValidationError(f"Start year must be between 1950 and {max_year}.")
        return year

    def clean(self):
        cleaned = super().clean()
        start_year = cleaned.get("start_year")
        end_year = cleaned.get("end_year")
        is_current = cleaned.get("is_current", False)
        max_end = timezone.now().year + 7

        if is_current:
            cleaned["end_year"] = None
        elif end_year is not None:
            if start_year and end_year < start_year:
                self.add_error("end_year", "End year cannot be earlier than start year.")
            if end_year > max_end:
                self.add_error("end_year", f"End year cannot exceed {max_end}.")
        return cleaned


class WorkExperienceForm(forms.ModelForm):
    class Meta:
        model = WorkExperience
        fields = (
            "job_title",
            "company_name",
            "location",
            "start_date",
            "end_date",
            "is_current",
            "description",
        )

    def clean_job_title(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("job_title", ""))
        if len(cleaned) < 2:
            raise DjangoValidationError("Job title must be at least 2 characters.")
        return cleaned[:150]

    def clean_company_name(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("company_name", ""))
        if len(cleaned) < 2:
            raise DjangoValidationError("Company name must be at least 2 characters.")
        return cleaned[:150]

    def clean_location(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("location", ""))[:120]

    def clean_description(self) -> str:
        return sanitize_multiline_text(self.cleaned_data.get("description", ""))[:3000]

    def clean_start_date(self):
        sd = self.cleaned_data["start_date"]
        if sd > timezone.localdate():
            raise DjangoValidationError("Start date cannot be in the future.")
        return sd

    def clean(self):
        cleaned = super().clean()
        start_date = cleaned.get("start_date")
        end_date = cleaned.get("end_date")
        is_current = cleaned.get("is_current", False)
        today = timezone.localdate()

        if is_current:
            cleaned["end_date"] = None
        else:
            if not end_date:
                self.add_error("end_date", "End date is required unless currently working here.")
            else:
                if start_date and end_date < start_date:
                    self.add_error("end_date", "End date cannot be earlier than start date.")
                if end_date > today:
                    self.add_error("end_date", "End date cannot be in the future.")
        return cleaned


class ResumeUploadForm(forms.Form):
    title = forms.CharField(max_length=150, required=False)
    file = forms.FileField(required=True)
    is_primary = forms.BooleanField(required=False, initial=True)

    def clean_title(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("title", ""))[:150]

    def clean_file(self):
        return _drf_to_django_error(validate_resume_file, self.cleaned_data.get("file"))
