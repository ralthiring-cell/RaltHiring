"""Admin views for masters CRUD, career advice articles, immutable audit logs, and site settings."""

from __future__ import annotations

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status as http_status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from core.exceptions import NotFoundAppError, ValidationAppError
from core.models import (
    Article,
    AuditLog,
    Department,
    EducationLevel,
    Industry,
    Location,
    SiteSetting,
    Skill,
)
from core.pagination import StandardPageNumberPagination
from core.permissions import IsModerator, IsSuperAdmin
from core.responses import api_response
from core.selectors import invalidate_masters_cache
from core.serializers import ArticleDetailOutputSerializer
from core.services import record_audit_log
from core.validators import StrictSerializerMixin, normalize_whitespace, sanitize_html, validate_safe_url
from jobs.services import invalidate_jobs_cache

MASTER_MODELS = {
    "industries": (Industry, ["id", "name", "slug", "icon", "display_order", "is_active"], ["name", "icon", "display_order", "is_active"]),
    "departments": (Department, ["id", "name", "slug", "display_order", "is_active"], ["name", "display_order", "is_active"]),
    "skills": (Skill, ["id", "name", "slug", "category", "is_active"], ["name", "category", "is_active"]),
    "locations": (Location, ["id", "city", "state", "country", "slug", "is_popular", "is_active"], ["city", "state", "country", "is_popular", "is_active"]),
    "education-levels": (EducationLevel, ["id", "name", "slug", "rank", "is_active"], ["name", "rank", "is_active"]),
}


def _resolve_master(resource: str):
    entry = MASTER_MODELS.get(resource)
    if entry is None:
        raise NotFoundAppError(f"Unknown master resource '{resource}'.")
    return entry


class AdminMasterListCreateView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], summary="List master records")
    def get(self, request: Request, resource: str) -> Response:
        model, read_fields, _ = _resolve_master(resource)
        rows = list(model.objects.all().values(*read_fields))
        return api_response(rows)

    @extend_schema(tags=["Admin"], summary="Create master record")
    def post(self, request: Request, resource: str) -> Response:
        model, read_fields, write_fields = _resolve_master(resource)
        unknown = sorted(set(request.data.keys()) - set(write_fields))
        if unknown:
            raise ValidationAppError(
                "Unknown field(s).", details=[{"field": f, "message": "Disallowed field."} for f in unknown]
            )
        payload = {k: v for k, v in request.data.items() if k in write_fields}
        for key in ("name", "city", "state", "country", "category"):
            if key in payload and isinstance(payload[key], str):
                payload[key] = normalize_whitespace(payload[key])
        obj = model.objects.create(**payload)
        invalidate_masters_cache()
        invalidate_jobs_cache()
        record_audit_log(
            actor=request.user,
            action="MASTER_CREATED",
            entity_type=model.__name__,
            entity_id=obj.id,
            request=request._request,
        )
        return api_response(
            {f: getattr(obj, f) for f in read_fields}, status=http_status.HTTP_201_CREATED
        )


class AdminMasterDetailView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], summary="Update master record")
    def patch(self, request: Request, resource: str, item_id: int) -> Response:
        model, read_fields, write_fields = _resolve_master(resource)
        obj = model.objects.filter(pk=item_id).first()
        if obj is None:
            raise NotFoundAppError("Master record not found.")
        unknown = sorted(set(request.data.keys()) - set(write_fields))
        if unknown:
            raise ValidationAppError("Unknown field(s).")
        for k, v in request.data.items():
            if k in write_fields:
                setattr(obj, k, normalize_whitespace(v) if isinstance(v, str) else v)
        obj.save()
        invalidate_masters_cache()
        invalidate_jobs_cache()
        record_audit_log(
            actor=request.user,
            action="MASTER_UPDATED",
            entity_type=model.__name__,
            entity_id=obj.id,
            request=request._request,
        )
        return api_response({f: getattr(obj, f) for f in read_fields})

    @extend_schema(tags=["Admin"], summary="Soft delete master record")
    def delete(self, request: Request, resource: str, item_id: int) -> Response:
        model, _, _ = _resolve_master(resource)
        obj = model.objects.filter(pk=item_id).first()
        if obj is None:
            raise NotFoundAppError("Master record not found.")
        obj.delete()
        invalidate_masters_cache()
        invalidate_jobs_cache()
        record_audit_log(
            actor=request.user,
            action="MASTER_DELETED",
            entity_type=model.__name__,
            entity_id=item_id,
            request=request._request,
        )
        return api_response({"deleted": True})


class AdminArticleWriteSerializer(StrictSerializerMixin, serializers.Serializer):
    title = serializers.CharField(max_length=200, required=False)
    category = serializers.CharField(max_length=80, required=False)
    excerpt = serializers.CharField(max_length=320, required=False)
    body = serializers.CharField(max_length=50000, required=False)
    cover_image_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    read_time_minutes = serializers.IntegerField(min_value=1, max_value=60, required=False)
    status = serializers.ChoiceField(choices=Article.Status.choices, required=False)

    def validate_cover_image_url(self, value: str) -> str:
        return validate_safe_url(value)


class AdminArticleListCreateView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], responses={200: ArticleDetailOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = Article.objects.select_related("author").order_by("-created_at")
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(ArticleDetailOutputSerializer(page, many=True).data)

    @extend_schema(
        tags=["Admin"], request=AdminArticleWriteSerializer, responses={201: ArticleDetailOutputSerializer}
    )
    def post(self, request: Request) -> Response:
        serializer = AdminArticleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        for req in ("title", "excerpt", "body"):
            if not d.get(req):
                raise ValidationAppError(f"Field '{req}' is required.")
        status_val = d.get("status", Article.Status.DRAFT)
        article = Article.objects.create(
            title=normalize_whitespace(d["title"]),
            category=normalize_whitespace(d.get("category", "Career Advice")),
            excerpt=normalize_whitespace(d["excerpt"]),
            body=sanitize_html(d["body"]),
            cover_image_url=d.get("cover_image_url", ""),
            read_time_minutes=d.get("read_time_minutes", 5),
            status=status_val,
            published_at=timezone.now() if status_val == Article.Status.PUBLISHED else None,
            author=request.user,
        )
        record_audit_log(
            actor=request.user,
            action="ARTICLE_CREATED",
            entity_type="Article",
            entity_id=article.id,
            request=request._request,
        )
        return api_response(
            ArticleDetailOutputSerializer(article).data, status=http_status.HTTP_201_CREATED
        )


class AdminArticleDetailView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], request=AdminArticleWriteSerializer)
    def patch(self, request: Request, article_id: int) -> Response:
        article = Article.objects.filter(pk=article_id).first()
        if article is None:
            raise NotFoundAppError("Article not found.")
        serializer = AdminArticleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        for field, value in serializer.validated_data.items():
            if field == "body":
                value = sanitize_html(value)
            elif field in ("title", "category", "excerpt"):
                value = normalize_whitespace(value)
            setattr(article, field, value)
        if article.status == Article.Status.PUBLISHED and not article.published_at:
            article.published_at = timezone.now()
        article.save()
        record_audit_log(
            actor=request.user,
            action="ARTICLE_UPDATED",
            entity_type="Article",
            entity_id=article.id,
            request=request._request,
        )
        return api_response(ArticleDetailOutputSerializer(article).data)

    @extend_schema(tags=["Admin"], summary="Soft delete article")
    def delete(self, request: Request, article_id: int) -> Response:
        article = Article.objects.filter(pk=article_id).first()
        if article is None:
            raise NotFoundAppError("Article not found.")
        article.delete()
        record_audit_log(
            actor=request.user,
            action="ARTICLE_DELETED",
            entity_type="Article",
            entity_id=article_id,
            request=request._request,
        )
        return api_response({"deleted": True})


class AuditLogOutputSerializer(serializers.ModelSerializer):
    actor_email = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor_id",
            "actor_email",
            "action",
            "entity_type",
            "entity_id",
            "description",
            "changes",
            "ip_address",
            "request_id",
            "created_at",
        ]
        read_only_fields = fields

    def get_actor_email(self, obj: AuditLog) -> str | None:
        return obj.actor.email if obj.actor else None


class AdminAuditLogListView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], responses={200: AuditLogOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = AuditLog.objects.select_related("actor").order_by("-created_at")
        action = (request.query_params.get("action") or "").strip()
        if action:
            qs = qs.filter(action__iexact=action)
        entity_type = (request.query_params.get("entity_type") or "").strip()
        if entity_type:
            qs = qs.filter(entity_type__iexact=entity_type)
        actor_id = request.query_params.get("actor_id")
        if actor_id and actor_id.isdigit():
            qs = qs.filter(actor_id=int(actor_id))
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(AuditLogOutputSerializer(page, many=True).data)


class SiteSettingOutputSerializer(serializers.ModelSerializer):
    class Meta:
        model = SiteSetting
        fields = ["id", "key", "value", "value_type", "description", "is_public", "updated_at"]
        read_only_fields = fields


class AdminSiteSettingsView(APIView):
    permission_classes = [IsSuperAdmin]

    @extend_schema(tags=["Admin"], responses={200: SiteSettingOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        return api_response(
            SiteSettingOutputSerializer(SiteSetting.objects.all().order_by("key"), many=True).data
        )

    @extend_schema(tags=["Admin"], summary="Update one or more site settings (super_admin only)")
    def patch(self, request: Request) -> Response:
        if not isinstance(request.data, dict) or not request.data:
            raise ValidationAppError("Provide a non-empty JSON object of {key: value} settings.")
        updated = []
        for key, value in request.data.items():
            setting = SiteSetting.objects.filter(key=key).first()
            if setting is None:
                raise NotFoundAppError(f"Unknown setting key '{key}'.")
            setting.value = str(value)
            setting.updated_by = request.user
            setting.save(update_fields=["value", "updated_by", "updated_at"])
            updated.append(setting)
        record_audit_log(
            actor=request.user,
            action="SITE_SETTINGS_UPDATED",
            entity_type="SiteSetting",
            entity_id=",".join(s.key for s in updated)[:64],
            request=request._request,
        )
        return api_response(SiteSettingOutputSerializer(updated, many=True).data)
