"""Admin/Recruiter views for company management and review moderation."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status as http_status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.selectors import get_scoped_company_id
from companies.models import Company, CompanyReview
from companies.serializers import CompanyDetailOutputSerializer, CompanyReviewOutputSerializer
from companies.services import recalculate_company_rating
from core.exceptions import ForbiddenAppError, NotFoundAppError, ValidationAppError
from core.models import Industry, Location
from core.pagination import StandardPageNumberPagination
from core.permissions import IsModerator, IsRecruiterOrStaff
from core.responses import api_response
from core.services import record_audit_log
from core.validators import StrictSerializerMixin, normalize_whitespace, sanitize_html, validate_safe_url
from notifications.models import Notification
from notifications.services import create_notification


class AdminCompanyWriteSerializer(StrictSerializerMixin, serializers.Serializer):
    name = serializers.CharField(max_length=160, required=False)
    tagline = serializers.CharField(max_length=200, required=False, allow_blank=True)
    description = serializers.CharField(max_length=8000, required=False, allow_blank=True)
    website = serializers.CharField(max_length=300, required=False, allow_blank=True)
    logo_url = serializers.CharField(max_length=500, required=False, allow_blank=True)
    industry_id = serializers.IntegerField(min_value=1, required=False)
    hq_location_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    company_size = serializers.ChoiceField(choices=Company.CompanySize.choices, required=False)
    founded_year = serializers.IntegerField(min_value=1800, max_value=2030, required=False, allow_null=True)
    is_verified = serializers.BooleanField(required=False)

    def validate_website(self, value: str) -> str:
        return validate_safe_url(value)

    def validate_logo_url(self, value: str) -> str:
        return validate_safe_url(value)


class ReviewModerateSerializer(StrictSerializerMixin, serializers.Serializer):
    decision = serializers.ChoiceField(choices=["approve", "reject"])
    note = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class AdminCompanyListCreateView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], responses={200: CompanyDetailOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        company_id = get_scoped_company_id(request.user)
        qs = Company.objects.select_related("industry", "hq_location").order_by("name")
        if company_id is not None:
            qs = qs.filter(pk=company_id)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(
            CompanyDetailOutputSerializer(page, many=True).data
        )

    @extend_schema(
        tags=["Admin"], request=AdminCompanyWriteSerializer, responses={201: CompanyDetailOutputSerializer}
    )
    def post(self, request: Request) -> Response:
        if get_scoped_company_id(request.user) is not None:
            raise ForbiddenAppError("Only moderators and super admins can create companies.")
        serializer = AdminCompanyWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        if not data.get("name") or not data.get("industry_id"):
            raise ValidationAppError("Both 'name' and 'industry_id' are required.")
        industry = Industry.objects.filter(pk=data["industry_id"]).first()
        if industry is None:
            raise ValidationAppError("Invalid industry_id.")
        hq = (
            Location.objects.filter(pk=data["hq_location_id"]).first()
            if data.get("hq_location_id")
            else None
        )
        is_ver = bool(data.get("is_verified", False))
        company = Company.objects.create(
            name=normalize_whitespace(data["name"]),
            tagline=normalize_whitespace(data.get("tagline", "")),
            description=sanitize_html(data.get("description", "")),
            website=data.get("website", ""),
            logo_url=data.get("logo_url", ""),
            industry=industry,
            hq_location=hq,
            company_size=data.get("company_size", Company.CompanySize.MID),
            founded_year=data.get("founded_year"),
            is_verified=is_ver,
            verified_at=timezone.now() if is_ver else None,
        )
        record_audit_log(
            actor=request.user,
            action="COMPANY_CREATED",
            entity_type="Company",
            entity_id=company.id,
            request=request._request,
        )
        return api_response(
            CompanyDetailOutputSerializer(company).data, status=http_status.HTTP_201_CREATED
        )


class AdminCompanyDetailView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], request=AdminCompanyWriteSerializer)
    def patch(self, request: Request, company_id: int) -> Response:
        scoped = get_scoped_company_id(request.user)
        if scoped is not None and scoped != company_id:
            raise ForbiddenAppError("You can only edit your own company.")
        company = Company.objects.select_related("industry", "hq_location").filter(pk=company_id).first()
        if company is None:
            raise NotFoundAppError("Company not found.")

        serializer = AdminCompanyWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)

        # Only staff can verify/unverify a company
        if "is_verified" in data:
            if scoped is not None:
                data.pop("is_verified")
            else:
                company.is_verified = data.pop("is_verified")
                company.verified_at = timezone.now() if company.is_verified else None

        if "industry_id" in data:
            ind = Industry.objects.filter(pk=data.pop("industry_id")).first()
            if ind is None:
                raise ValidationAppError("Invalid industry_id.")
            company.industry = ind
        if "hq_location_id" in data:
            hq_id = data.pop("hq_location_id")
            company.hq_location = Location.objects.filter(pk=hq_id).first() if hq_id else None
        if "description" in data:
            data["description"] = sanitize_html(data["description"])
        if "name" in data:
            data["name"] = normalize_whitespace(data["name"])

        for field, value in data.items():
            setattr(company, field, value)
        company.save()
        record_audit_log(
            actor=request.user,
            action="COMPANY_UPDATED",
            entity_type="Company",
            entity_id=company.id,
            request=request._request,
        )
        return api_response(CompanyDetailOutputSerializer(company).data)

    @extend_schema(tags=["Admin"], summary="Soft delete company (staff only)")
    def delete(self, request: Request, company_id: int) -> Response:
        if get_scoped_company_id(request.user) is not None:
            raise ForbiddenAppError("Only moderators and super admins can delete companies.")
        company = Company.objects.filter(pk=company_id).first()
        if company is None:
            raise NotFoundAppError("Company not found.")
        company.delete()
        record_audit_log(
            actor=request.user,
            action="COMPANY_DELETED",
            entity_type="Company",
            entity_id=company.id,
            request=request._request,
        )
        return api_response({"deleted": True})


class AdminReviewListView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], responses={200: CompanyReviewOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = CompanyReview.objects.select_related("company", "author").order_by("-created_at")
        st = (request.query_params.get("status") or "").strip()
        if st in CompanyReview.Status.values:
            qs = qs.filter(status=st)
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(
            CompanyReviewOutputSerializer(page, many=True).data
        )


class AdminReviewModerateView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], request=ReviewModerateSerializer)
    @transaction.atomic
    def post(self, request: Request, review_id: int) -> Response:
        review = CompanyReview.objects.select_related("company", "author").filter(pk=review_id).first()
        if review is None:
            raise NotFoundAppError("Review not found.")
        serializer = ReviewModerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        decision = serializer.validated_data["decision"]
        review.status = (
            CompanyReview.Status.APPROVED if decision == "approve" else CompanyReview.Status.REJECTED
        )
        review.moderated_by = request.user
        review.moderated_at = timezone.now()
        review.moderation_note = serializer.validated_data.get("note", "")
        review.save(
            update_fields=["status", "moderated_by", "moderated_at", "moderation_note", "updated_at"]
        )
        recalculate_company_rating(review.company)

        if review.author:
            create_notification(
                user=review.author,
                notif_type=Notification.Type.REVIEW_MODERATED,
                title=f"Company review {review.status}",
                body=f"Your review for {review.company.name} was {review.status}.",
                link=f"/user/company-detail.html?slug={review.company.slug}",
            )
        record_audit_log(
            actor=request.user,
            action=f"REVIEW_{decision.upper()}D",
            entity_type="CompanyReview",
            entity_id=review.id,
            request=request._request,
        )
        return api_response(
            {
                "id": review.id,
                "status": review.status,
                "company_avg_rating": str(review.company.avg_rating),
                "company_reviews_count": review.company.reviews_count,
            }
        )
