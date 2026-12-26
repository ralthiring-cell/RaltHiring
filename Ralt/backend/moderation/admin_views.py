"""Admin/Moderator/Recruiter API views for Job Moderation Queue, Reports/Appeals, Blocklist, and KYC."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status as http_status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.selectors import get_scoped_company_id
from companies.models import Company
from core.exceptions import NotFoundAppError, ValidationAppError
from core.features import require_feature
from core.permissions import IsModerator, IsRecruiterOrStaff
from core.responses import api_response
from core.validators import StrictSerializerMixin
from jobs.models import Job
from moderation.models import (
    BlocklistEntry,
    CompanyKYCDocument,
    ContentReport,
    JobModerationReview,
    ReportAppeal,
)
from moderation.services import (
    REASON_TEMPLATES,
    confirm_domain_kyc_token,
    create_domain_kyc_token,
    decide_job_moderation,
    get_kyc_download_url,
    handle_content_report,
    review_kyc_document,
)


class ModerationDecisionSerializer(StrictSerializerMixin, serializers.Serializer):
    decision = serializers.ChoiceField(
        choices=[
            JobModerationReview.Decision.APPROVED,
            JobModerationReview.Decision.NEEDS_CHANGES,
            JobModerationReview.Decision.REJECTED,
        ]
    )
    reason_template = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ModerationBulkSerializer(StrictSerializerMixin, serializers.Serializer):
    job_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=100
    )
    decision = serializers.ChoiceField(
        choices=[JobModerationReview.Decision.APPROVED, JobModerationReview.Decision.REJECTED]
    )
    reason_template = serializers.CharField(max_length=80, required=False, allow_blank=True, default="")
    notes = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class ReportHandleSerializer(StrictSerializerMixin, serializers.Serializer):
    status = serializers.ChoiceField(
        choices=[
            ContentReport.Status.UNDER_REVIEW,
            ContentReport.Status.RESOLVED,
            ContentReport.Status.DISMISSED,
        ]
    )
    action_taken = serializers.ChoiceField(
        choices=["", "hide_job", "suspend_company", "hide_review", "warn_user"],
        required=False,
        default="",
    )
    resolution_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class AppealReviewSerializer(StrictSerializerMixin, serializers.Serializer):
    status = serializers.ChoiceField(choices=[ReportAppeal.Status.UPHELD, ReportAppeal.Status.OVERTURNED])
    review_note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class KYCReviewSerializer(StrictSerializerMixin, serializers.Serializer):
    status = serializers.ChoiceField(choices=[CompanyKYCDocument.Status.APPROVED, CompanyKYCDocument.Status.REJECTED])
    note = serializers.CharField(max_length=300, required=False, allow_blank=True, default="")
    valid_days = serializers.IntegerField(min_value=30, max_value=1095, required=False, default=365)


class BlocklistWriteSerializer(StrictSerializerMixin, serializers.Serializer):
    kind = serializers.ChoiceField(choices=BlocklistEntry.Kind.choices)
    value = serializers.CharField(min_length=2, max_length=200)
    reason = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")


class AdminModerationQueueView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], summary="List pending/decided job moderation queue")
    def get(self, request: Request) -> Response:
        require_feature("JOB_MODERATION")
        dec = (request.query_params.get("decision") or "pending").strip()
        qs = (
            JobModerationReview.objects.select_related("job", "job__company", "submitted_by", "reviewer")
            .prefetch_related("job__risk_assessments")
            .order_by("sla_due_at", "-created_at")
        )
        if dec in JobModerationReview.Decision.values:
            qs = qs.filter(decision=dec)

        items = []
        for rev in qs[:100]:
            latest_risk = rev.job.risk_assessments.first()
            items.append(
                {
                    "id": rev.id,
                    "job_id": rev.job.id,
                    "job_title": rev.job.title,
                    "job_slug": rev.job.slug,
                    "job_status": rev.job.status,
                    "company_name": rev.job.company.name,
                    "verification_level": rev.job.company.verification_level,
                    "submitted_by": rev.submitted_by.full_name if rev.submitted_by else "—",
                    "decision": rev.decision,
                    "reason_template": rev.reason_template,
                    "notes": rev.notes,
                    "diff_json": rev.diff_json,
                    "risk_score": rev.risk_score,
                    "risk_level": latest_risk.level if latest_risk else "low",
                    "risk_reasons": latest_risk.reasons if latest_risk else [],
                    "sla_due_at": rev.sla_due_at.isoformat(),
                    "sla_breached": rev.decision == "pending" and rev.sla_due_at < timezone.now(),
                    "created_at": rev.created_at.isoformat(),
                }
            )
        return api_response(items, meta={"reason_templates": REASON_TEMPLATES})


class AdminModerationDecideView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], request=ModerationDecisionSerializer)
    def post(self, request: Request, job_id: int) -> Response:
        require_feature("JOB_MODERATION")
        job = Job.objects.select_related("company", "created_by").filter(pk=job_id).first()
        if job is None:
            raise NotFoundAppError("Job not found.")
        serializer = ModerationDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rev = decide_job_moderation(
            moderator=request.user,
            job=job,
            request=request._request,
            **serializer.validated_data,
        )
        return api_response(
            {"review_id": rev.id, "job_id": job.id, "job_status": job.status, "decision": rev.decision}
        )


class AdminModerationBulkView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], request=ModerationBulkSerializer)
    @transaction.atomic
    def post(self, request: Request) -> Response:
        require_feature("JOB_MODERATION")
        serializer = ModerationBulkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        jobs = list(
            Job.objects.select_related("company", "created_by").filter(
                pk__in=serializer.validated_data["job_ids"]
            )
        )
        for job in jobs:
            decide_job_moderation(
                moderator=request.user,
                job=job,
                decision=serializer.validated_data["decision"],
                reason_template=serializer.validated_data.get("reason_template", ""),
                notes=serializer.validated_data.get("notes", ""),
                request=request._request,
            )
        return api_response({"updated": len(jobs), "decision": serializer.validated_data["decision"]})


class AdminReportsQueueView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], summary="List user reports & appeals queue")
    def get(self, request: Request) -> Response:
        require_feature("REPORTS")
        status_param = (request.query_params.get("status") or "").strip()
        qs = ContentReport.objects.select_related("handled_by").prefetch_related("appeals").order_by("-created_at")
        if status_param in ContentReport.Status.values:
            qs = qs.filter(status=status_param)
        # Reporter identity intentionally omitted/protected in default queue output
        data = [
            {
                "id": r.id,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "reason": r.reason,
                "reason_label": r.get_reason_display(),
                "details": r.details,
                "status": r.status,
                "action_taken": r.action_taken,
                "resolution_note": r.resolution_note,
                "auto_hidden_triggered": r.auto_hidden_triggered,
                "appeals": [
                    {"id": ap.id, "message": ap.message, "status": ap.status, "created_at": ap.created_at.isoformat()}
                    for ap in r.appeals.all()
                ],
                "created_at": r.created_at.isoformat(),
            }
            for r in qs[:100]
        ]
        return api_response(data)


class AdminReportHandleView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], request=ReportHandleSerializer)
    def post(self, request: Request, report_id: int) -> Response:
        require_feature("REPORTS")
        report = ContentReport.objects.filter(pk=report_id).first()
        if report is None:
            raise NotFoundAppError("Report not found.")
        serializer = ReportHandleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = handle_content_report(
            moderator=request.user,
            report=report,
            request=request._request,
            **serializer.validated_data,
        )
        return api_response({"id": updated.id, "status": updated.status, "action_taken": updated.action_taken})


class AdminAppealReviewView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], request=AppealReviewSerializer)
    def post(self, request: Request, appeal_id: int) -> Response:
        require_feature("REPORTS")
        appeal = ReportAppeal.objects.select_related("report").filter(pk=appeal_id).first()
        if appeal is None:
            raise NotFoundAppError("Appeal not found.")
        serializer = AppealReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        appeal.status = serializer.validated_data["status"]
        appeal.review_note = serializer.validated_data.get("review_note", "")
        appeal.reviewed_by = request.user
        appeal.reviewed_at = timezone.now()
        appeal.save()
        if appeal.status == ReportAppeal.Status.OVERTURNED and appeal.report.target_type == "job":
            Job.objects.filter(pk=appeal.report.target_id).update(status=Job.Status.PUBLISHED)
        return api_response({"id": appeal.id, "status": appeal.status})


class AdminBlocklistView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], summary="List blocklisted URLs, phones, emails, and keywords")
    def get(self, request: Request) -> Response:
        items = list(
            BlocklistEntry.objects.filter(is_active=True).values("id", "kind", "value", "reason", "created_at")
        )
        return api_response(items)

    @extend_schema(tags=["Admin"], request=BlocklistWriteSerializer)
    def post(self, request: Request) -> Response:
        serializer = BlocklistWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        entry, _ = BlocklistEntry.objects.update_or_create(
            kind=serializer.validated_data["kind"],
            value=serializer.validated_data["value"].strip().lower(),
            defaults={
                "reason": serializer.validated_data.get("reason", ""),
                "is_active": True,
                "created_by": request.user,
            },
        )
        return api_response({"id": entry.id, "kind": entry.kind, "value": entry.value}, status=http_status.HTTP_201_CREATED)


class AdminKYCListCreateView(APIView):
    permission_classes = [IsRecruiterOrStaff]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(tags=["Admin"], summary="List KYC docs (scoped for recruiters, all for moderators)")
    def get(self, request: Request) -> Response:
        require_feature("COMPANY_KYC")
        qs = CompanyKYCDocument.objects.select_related("company", "uploaded_by").order_by("-created_at")
        company_id = get_scoped_company_id(request.user)
        if company_id is not None:
            qs = qs.filter(company_id=company_id)
        data = [
            {
                "id": d.id,
                "company_id": d.company_id,
                "company_name": d.company.name,
                "verification_level": d.company.verification_level,
                "doc_type": d.doc_type,
                "doc_type_label": d.get_doc_type_display(),
                "document_number": d.document_number,
                "domain_email": d.domain_email,
                "status": d.status,
                "review_note": d.review_note,
                "expires_at": d.expires_at.isoformat() if d.expires_at else None,
                "download": get_kyc_download_url(d, request.user.id),
                "created_at": d.created_at.isoformat(),
            }
            for d in qs[:100]
        ]
        return api_response(data)

    @extend_schema(tags=["Admin"], summary="Upload GST/CIN/incorporation doc or request domain verification")
    def post(self, request: Request) -> Response:
        require_feature("COMPANY_KYC")
        company_id = get_scoped_company_id(request.user)
        if company_id is None:
            raw_cid = request.data.get("company_id")
            if not raw_cid or not str(raw_cid).isdigit():
                raise ValidationAppError("company_id is required for staff uploads.")
            company_id = int(raw_cid)
        company = Company.objects.filter(pk=company_id).first()
        if company is None:
            raise NotFoundAppError("Company not found.")

        doc_type = str(request.data.get("doc_type") or "").strip()
        if doc_type == CompanyKYCDocument.DocType.DOMAIN_OTP:
            domain_email = str(request.data.get("domain_email") or "")
            token = create_domain_kyc_token(company=company, domain_email=domain_email, user=request.user)
            return api_response({"company_id": company.id, "verification_token": token}, status=http_status.HTTP_201_CREATED)

        if doc_type not in {
            CompanyKYCDocument.DocType.GST,
            CompanyKYCDocument.DocType.CIN,
            CompanyKYCDocument.DocType.INCORPORATION,
        }:
            raise ValidationAppError("Invalid doc_type.")

        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise ValidationAppError("Please attach a PDF/JPG/PNG KYC document.")
        if uploaded.size > 5 * 1024 * 1024:
            raise ValidationAppError("KYC document must be 5 MB or smaller.")

        doc = CompanyKYCDocument.objects.create(
            company=company,
            uploaded_by=request.user,
            doc_type=doc_type,
            document_number=str(request.data.get("document_number") or "")[:80],
            file=uploaded,
            original_filename=uploaded.name[:255],
            status=CompanyKYCDocument.Status.PENDING,
        )
        return api_response({"id": doc.id, "status": doc.status}, status=http_status.HTTP_201_CREATED)


class AdminKYCDomainConfirmView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], summary="Confirm company-domain verification token")
    def post(self, request: Request) -> Response:
        require_feature("COMPANY_KYC")
        token = str(request.data.get("token") or "")
        company = confirm_domain_kyc_token(token=token, user=request.user)
        return api_response({"company_id": company.id, "verification_level": company.verification_level})


class AdminKYCReviewView(APIView):
    permission_classes = [IsModerator]

    @extend_schema(tags=["Admin"], request=KYCReviewSerializer)
    def post(self, request: Request, kyc_id: int) -> Response:
        require_feature("COMPANY_KYC")
        doc = CompanyKYCDocument.objects.select_related("company").filter(pk=kyc_id).first()
        if doc is None:
            raise NotFoundAppError("KYC document not found.")
        serializer = KYCReviewSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = review_kyc_document(
            moderator=request.user,
            kyc_doc=doc,
            request=request._request,
            **serializer.validated_data,
        )
        return api_response(
            {
                "id": updated.id,
                "status": updated.status,
                "verification_level": updated.company.verification_level,
                "expires_at": updated.expires_at.isoformat() if updated.expires_at else None,
            }
        )
