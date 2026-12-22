"""Reusable BaseForm / BaseModelForm applying sanitization, normalization, and field error styling."""
from django import forms
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers as drf_serializers

from .sanitization import sanitize_multiline_text, sanitize_plain_text


def run_validator(fn, *args, **kwargs):
    """Bridge DRF/core validator functions to Django Form ValidationError."""
    try:
        return fn(*args, **kwargs)
    except drf_serializers.ValidationError as exc:
        msgs = exc.detail if isinstance(exc.detail, list) else [str(exc.detail)]
        raise DjangoValidationError(msgs)


class _SanitizingFormMixin:
    """Strip whitespace, remove HTML tags (via nh3), normalize emails, and mark invalid Bootstrap fields."""

    error_css_class = "is-invalid"
    required_css_class = "required"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field_name, field in self.fields.items():
            if isinstance(field, forms.CharField):
                field.strip = True
            if self.is_bound and field_name in self.errors:
                existing_cls = field.widget.attrs.get("class", "")
                if "is-invalid" not in existing_cls.split():
                    field.widget.attrs["class"] = f"{existing_cls} is-invalid".strip()

    def _clean_fields(self):
        super()._clean_fields()
        for name, field in self.fields.items():
            if name not in self.cleaned_data:
                continue
            val = self.cleaned_data[name]
            if not isinstance(val, str):
                continue
            if isinstance(field, forms.EmailField):
                self.cleaned_data[name] = val.strip().lower()
            elif isinstance(field.widget, forms.PasswordInput):
                continue
            elif isinstance(field.widget, forms.Textarea):
                self.cleaned_data[name] = sanitize_multiline_text(val)
            else:
                self.cleaned_data[name] = sanitize_plain_text(val)


class BaseForm(_SanitizingFormMixin, forms.Form):
    """Base non-model form with XSS stripping and email normalization."""


class BaseModelForm(_SanitizingFormMixin, forms.ModelForm):
    """Base model form with XSS stripping and email normalization."""
