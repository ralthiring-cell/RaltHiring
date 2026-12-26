"""Shared base models, master data, career articles, site settings, and audit log."""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify


class TimeStampedModel(models.Model):
    """Abstract base providing UTC created/updated timestamps."""

    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class SoftDeleteQuerySet(models.QuerySet):
    """QuerySet supporting reversible soft deletion."""

    def delete(self) -> tuple[int, dict[str, int]]:
        count = self.update(is_deleted=True, deleted_at=timezone.now())
        return count, {self.model._meta.label: count}

    def hard_delete(self) -> tuple[int, dict[str, int]]:
        return super().delete()

    def alive(self) -> SoftDeleteQuerySet:
        return self.filter(is_deleted=False)

    def dead(self) -> SoftDeleteQuerySet:
        return self.filter(is_deleted=True)


class SoftDeleteManager(models.Manager):
    """Default manager that excludes soft-deleted rows."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        return SoftDeleteQuerySet(self.model, using=self._db).filter(is_deleted=False)


class AllObjectsManager(models.Manager):
    """Unfiltered manager including soft-deleted rows (admin/audit use)."""

    def get_queryset(self) -> SoftDeleteQuerySet:
        return SoftDeleteQuerySet(self.model, using=self._db)


class SoftDeleteModel(TimeStampedModel):
    """Abstract base providing timestamps plus soft deletion."""

    is_deleted = models.BooleanField(default=False, db_index=True)
    deleted_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True

    def delete(self, using: str | None = None, keep_parents: bool = False) -> None:
        self.is_deleted = True
        self.deleted_at = timezone.now()
        self.save(update_fields=["is_deleted", "deleted_at", "updated_at"])

    def restore(self) -> None:
        self.is_deleted = False
        self.deleted_at = None
        self.save(update_fields=["is_deleted", "deleted_at", "updated_at"])


def generate_unique_slug(instance: models.Model, value: str, max_length: int = 160) -> str:
    """Build a collision-free slug using the instance's unfiltered manager."""
    base = slugify(value)[: max_length - 10] or "item"
    candidate = base
    manager = getattr(instance.__class__, "all_objects", instance.__class__.objects)
    qs = manager.all()
    if instance.pk:
        qs = qs.exclude(pk=instance.pk)
    counter = 2
    while qs.filter(slug=candidate).exists():
        candidate = f"{base}-{counter}"
        counter += 1
    return candidate


# ---------------------------------------------------------------------------
# Master Data Tables
# ---------------------------------------------------------------------------


class Industry(SoftDeleteModel):
    """Job and company industry taxonomy (e.g., IT & Software, FinTech)."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    icon = models.CharField(max_length=60, blank=True, default="briefcase")
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "core_industry"
        ordering = ["display_order", "name"]
        verbose_name_plural = "industries"

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(self, self.name, max_length=140)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Department(SoftDeleteModel):
    """Functional department taxonomy (e.g., Engineering, Product, Marketing)."""

    name = models.CharField(max_length=120, unique=True)
    slug = models.SlugField(max_length=140, unique=True)
    display_order = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "core_department"
        ordering = ["display_order", "name"]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(self, self.name, max_length=140)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Skill(SoftDeleteModel):
    """Normalized skill tag used by jobs, candidate profiles, and resume parsing."""

    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True)
    category = models.CharField(max_length=60, blank=True, default="general", db_index=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "core_skill"
        ordering = ["name"]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(self, self.name, max_length=100)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Location(SoftDeleteModel):
    """Indian city/region master record."""

    city = models.CharField(max_length=100)
    state = models.CharField(max_length=100)
    country = models.CharField(max_length=80, default="India")
    slug = models.SlugField(max_length=140, unique=True)
    is_popular = models.BooleanField(default=False, db_index=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "core_location"
        ordering = ["-is_popular", "city"]
        constraints = [
            models.UniqueConstraint(
                fields=["city", "state", "country"], name="uniq_location_city_state_country"
            )
        ]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(self, self.city, max_length=140)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return f"{self.city}, {self.state}"


class EducationLevel(SoftDeleteModel):
    """Ordered education qualification levels (e.g., B.Tech, MBA, Ph.D.)."""

    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True)
    rank = models.PositiveSmallIntegerField(default=0, help_text="Higher rank = higher degree.")
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "core_education_level"
        ordering = ["rank", "name"]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(self, self.name, max_length=120)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


# ---------------------------------------------------------------------------
# Content, Settings & Immutable Audit Log
# ---------------------------------------------------------------------------


class Article(SoftDeleteModel):
    """Career advice articles managed via the Admin panel."""

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True)
    category = models.CharField(max_length=80, default="Career Advice")
    excerpt = models.CharField(max_length=320)
    body = models.TextField(help_text="Sanitized HTML/Markdown content.")
    cover_image_url = models.URLField(max_length=500, blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="articles",
    )
    read_time_minutes = models.PositiveSmallIntegerField(default=5)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    published_at = models.DateTimeField(null=True, blank=True)
    views_count = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "core_article"
        ordering = ["-published_at", "-created_at"]
        indexes = [
            models.Index(fields=["status", "-published_at"], name="idx_article_status_pub"),
        ]

    def save(self, *args, **kwargs) -> None:
        if not self.slug:
            self.slug = generate_unique_slug(self, self.title, max_length=220)
        if self.status == self.Status.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.title


class SiteSetting(TimeStampedModel):
    """Typed key-value runtime settings editable by super_admin."""

    class ValueType(models.TextChoices):
        STRING = "string", "String"
        INTEGER = "integer", "Integer"
        BOOLEAN = "boolean", "Boolean"
        JSON = "json", "JSON"

    key = models.CharField(max_length=100, unique=True)
    value = models.TextField(blank=True)
    value_type = models.CharField(max_length=20, choices=ValueType.choices, default=ValueType.STRING)
    description = models.CharField(max_length=255, blank=True)
    is_public = models.BooleanField(default=False, help_text="Expose safely to public frontend.")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="updated_settings",
    )

    class Meta:
        db_table = "core_site_setting"
        ordering = ["key"]

    def __str__(self) -> str:
        return self.key


class AuditLog(TimeStampedModel):
    """Immutable append-only audit trail for every admin, recruiter, and security action."""

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    action = models.CharField(max_length=80)
    entity_type = models.CharField(max_length=80)
    entity_id = models.CharField(max_length=64, blank=True)
    description = models.CharField(max_length=500, blank=True)
    changes = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    request_id = models.CharField(max_length=64, blank=True, db_index=True)

    class Meta:
        db_table = "core_audit_log"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["actor", "-created_at"], name="idx_audit_actor_created"),
            models.Index(
                fields=["entity_type", "entity_id", "-created_at"], name="idx_audit_entity_created"
            ),
            models.Index(fields=["action", "-created_at"], name="idx_audit_action_created"),
        ]

    def __str__(self) -> str:
        return f"{self.action} on {self.entity_type}:{self.entity_id}"


# Re-export DPDP privacy models so Django migrations auto-discover them under `core`.
from core.privacy_models import (  # noqa: E402, F401
    AccountDeletionRequest,
    ConsentLog,
    DataExportRequest,
)
