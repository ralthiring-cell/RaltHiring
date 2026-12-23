"""Strict serializers for saved-search job alerts."""

from __future__ import annotations

from rest_framework import serializers

from core.validators import StrictSerializerMixin, normalize_whitespace
from jobs.models import JobAlert


class JobAlertOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = JobAlert
        fields = [
            "id",
            "name",
            "keywords",
            "filters",
            "frequency",
            "is_active",
            "last_sent_at",
            "created_at",
        ]
        read_only_fields = fields


class JobAlertCreateSerializer(StrictSerializerMixin, serializers.Serializer):
    name = serializers.CharField(max_length=120)
    keywords = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    filters = serializers.DictField(required=False, default=dict)
    frequency = serializers.ChoiceField(
        choices=JobAlert.Frequency.choices, default=JobAlert.Frequency.DAILY
    )
    is_active = serializers.BooleanField(required=False, default=True)

    def validate_name(self, value: str) -> str:
        return normalize_whitespace(value)

    def validate_keywords(self, value: str) -> str:
        return normalize_whitespace(value)


class JobAlertPatchSerializer(StrictSerializerMixin, serializers.Serializer):
    name = serializers.CharField(max_length=120, required=False)
    keywords = serializers.CharField(max_length=200, required=False, allow_blank=True)
    filters = serializers.DictField(required=False)
    frequency = serializers.ChoiceField(choices=JobAlert.Frequency.choices, required=False)
    is_active = serializers.BooleanField(required=False)
