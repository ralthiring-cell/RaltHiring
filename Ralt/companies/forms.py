"""Django Forms with strict server-side validation for Employer Company Profile."""
from urllib.parse import urlparse

from django import forms
from django.core.exceptions import ValidationError as DjangoValidationError
from django.utils import timezone
from rest_framework import serializers

from core.choices import CompanySizeChoices
from core.sanitization import sanitize_multiline_text, sanitize_plain_text
from core.validators import (
    reencode_image_upload,
    validate_company_linkedin_url,
    validate_company_website,
    validate_email_address,
    validate_gstin,
    validate_indian_phone,
)

from .models import Company

INDUSTRY_CHOICES = [
    ("", "Select industry"),
    ("IT & Software", "IT & Software"),
    ("FinTech", "FinTech"),
    ("Banking & Finance", "Banking & Finance"),
    ("E-Commerce", "E-Commerce"),
    ("E-Commerce & Cloud", "E-Commerce & Cloud"),
    ("Consulting", "Consulting"),
    ("Consulting & IT", "Consulting & IT"),
    ("Healthcare", "Healthcare"),
    ("Education", "Education"),
    ("Telecom", "Telecom"),
    ("Manufacturing", "Manufacturing"),
    ("Media & Entertainment", "Media & Entertainment"),
    ("Other", "Other"),
]


def _drf_to_django(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except serializers.ValidationError as exc:
        msgs = exc.detail if isinstance(exc.detail, list) else [str(exc.detail)]
        raise DjangoValidationError(msgs)


class CompanyProfileEditForm(forms.ModelForm):
    """Edit form for an employer's own Company profile + recruiter designation."""

    designation = forms.CharField(max_length=100, required=False)
    industry = forms.ChoiceField(choices=INDUSTRY_CHOICES, required=False)
    company_size = forms.ChoiceField(
        choices=[("", "Select company size")] + list(CompanySizeChoices.choices),
        required=False,
    )
    website = forms.CharField(max_length=255, required=False)
    linkedin_url = forms.CharField(max_length=255, required=False)
    logo = forms.ImageField(required=False)

    class Meta:
        model = Company
        fields = (
            "name",
            "industry",
            "company_size",
            "founded_year",
            "website",
            "linkedin_url",
            "headquarters",
            "city",
            "state",
            "address",
            "contact_email",
            "contact_phone",
            "gstin",
            "about",
            "logo",
        )

    def __init__(self, *args, employer_profile=None, **kwargs):
        self.employer_profile = employer_profile
        self.domain_warning = ""
        super().__init__(*args, **kwargs)
        if not self.is_bound and employer_profile is not None:
            self.fields["designation"].initial = employer_profile.designation or ""
        if self.instance and self.instance.pk:
            # Allow existing non-standard industry value to still render cleanly
            cur_ind = (self.instance.industry or "").strip()
            if cur_ind and all(cur_ind != k for k, _ in INDUSTRY_CHOICES):
                self.fields["industry"].choices = INDUSTRY_CHOICES + [(cur_ind, cur_ind)]
            cur_size = (self.instance.company_size or "").strip()
            valid_sizes = {k for k, _ in self.fields["company_size"].choices}
            if cur_size and cur_size not in valid_sizes:
                self.fields["company_size"].choices = list(self.fields["company_size"].choices) + [
                    (cur_size, cur_size)
                ]

    def clean_name(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("name", ""))
        if len(cleaned) < 2 or len(cleaned) > 100:
            raise DjangoValidationError("Company name must be between 2 and 100 characters.")
        qs = Company.all_objects.filter(name__iexact=cleaned)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise DjangoValidationError("Another company with this name already exists.")
        return cleaned

    def clean_designation(self) -> str:
        cleaned = sanitize_plain_text(self.cleaned_data.get("designation", ""))
        if cleaned and (len(cleaned) < 2 or len(cleaned) > 100):
            raise DjangoValidationError("Designation must be between 2 and 100 characters.")
        return cleaned

    def clean_industry(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("industry", ""))[:100]

    def clean_company_size(self) -> str:
        val = sanitize_plain_text(self.cleaned_data.get("company_size", ""))
        allowed = {k for k, _ in self.fields["company_size"].choices if k}
        if val and val not in allowed:
            raise DjangoValidationError("Select a valid company size option.")
        return val

    def clean_founded_year(self):
        year = self.cleaned_data.get("founded_year")
        current_year = timezone.now().year
        if year is not None and (year < 1900 or year > current_year):
            raise DjangoValidationError(
                f"Founded year must be between 1900 and {current_year}."
            )
        return year

    def clean_website(self) -> str:
        return _drf_to_django(
            validate_company_website, self.cleaned_data.get("website", "")
        )

    def clean_linkedin_url(self) -> str:
        return _drf_to_django(
            validate_company_linkedin_url, self.cleaned_data.get("linkedin_url", "")
        )

    def clean_headquarters(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("headquarters", ""))[:120]

    def clean_city(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("city", ""))[:100]

    def clean_state(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("state", ""))[:100]

    def clean_address(self) -> str:
        return sanitize_plain_text(self.cleaned_data.get("address", ""))[:255]

    def clean_contact_email(self) -> str:
        raw = (self.cleaned_data.get("contact_email") or "").strip()
        if not raw:
            return ""
        return _drf_to_django(validate_email_address, raw)

    def clean_contact_phone(self) -> str:
        raw = (self.cleaned_data.get("contact_phone") or "").strip()
        if not raw:
            return ""
        return _drf_to_django(validate_indian_phone, raw)

    def clean_gstin(self) -> str:
        return _drf_to_django(validate_gstin, self.cleaned_data.get("gstin", ""))

    def clean_about(self) -> str:
        raw = self.cleaned_data.get("about", "") or ""
        cleaned = sanitize_multiline_text(raw)
        if not cleaned:
            return ""
        alpha_count = sum(1 for ch in cleaned if ch.isalpha())
        if len(cleaned) < 50 or len(cleaned) > 2000 or alpha_count < 10:
            raise DjangoValidationError(
                "About company must be between 50 and 2000 characters."
            )
        return cleaned

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and hasattr(logo, "size"):
            return _drf_to_django(reencode_image_upload, logo)
        return logo

    def clean(self):
        cleaned = super().clean()
        website = (cleaned.get("website") or "").strip()
        contact_email = (cleaned.get("contact_email") or "").strip()
        if website and contact_email and "@" in contact_email:
            email_domain = contact_email.rsplit("@", 1)[-1].lower()
            web_host = (urlparse(website).hostname or "").lower()
            if web_host.startswith("www."):
                web_host = web_host[4:]
            if web_host and email_domain != web_host and not email_domain.endswith(f".{web_host}"):
                self.domain_warning = (
                    f"Heads up: your contact email domain ({email_domain}) does not match "
                    f"your website domain ({web_host})."
                )
        return cleaned
