"""Admin/Recruiter ATS views: scoped pipeline, Kanban counts, notes, bulk status, CSV/XLSX export."""

from __future__ import annotations

import csv
import io

from django.db import transaction
from django.db.models import Count, Prefetch, Q
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema
from openpyxl import Workbook
from rest_framework import serializers, status as http_status
from rest_framework.negotiation import DefaultContentNegotiation
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.selectors import get_scoped_company_id
from applications.interview_views import InterviewOutputSerializer
from applications.models import (
    Application,
    ApplicationStatusHistory,
    Interview,
    RecruiterNote,
    ScreeningAnswer,
)
from applications.serializers import (
    ApplicationDetailOutputSerializer,
    ApplicationListOutputSerializer,
)
from applications.services import transition_application_status
from core.exceptions import NotFoundAppError, ValidationAppError
from core.pagination import StandardPageNumberPagination
from core.permissions import IsRecruiterOrStaff
from core.responses import api_response
from core.validators import StrictSerializerMixin, escape_like_wildcards
from jobs.matching import build_snapshots_for_users, compute_job_match
from jobs.models import JobSkill
from profiles.assessment_models import VerifiedSkillBadge
from profiles.services import generate_signed_resume_url


def _neutralize_csv_cell(value: object) -> str:
    """Prevent CSV/Excel formula injection (=, +, -, @, tab, CR)."""
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return f"'{text}"
    return text


def _scoped_apps_qs(user):
    company_id = get_scoped_company_id(user)
    qs = (
        Application.objects.select_related(
            "job", "job__company", "job__location", "candidate", "resume"
        )
        .prefetch_related(
            Prefetch(
                "job__skill_links",
                queryset=JobSkill.objects.select_related("skill").order_by("-is_required", "skill__name"),
            )
        )
        .order_by("-created_at")
    )
    if company_id is not None:
        qs = qs.filter(job__company_id=company_id)
    return qs


def _build_candidate_badges_map(user_ids: list[int]) -> dict[int, list[dict]]:
    if not user_ids:
        return {}
    badges_map: dict[int, list[dict]] = {}
    for badge in (
        VerifiedSkillBadge.objects.select_related("skill")
        .filter(user_id__in=set(user_ids))
        .order_by("-best_score_pct")
    ):
        badges_map.setdefault(badge.user_id, []).append(
            {
                "skill_name": badge.skill.name,
                "skill_slug": badge.skill.slug,
                "best_score_pct": badge.best_score_pct,
            }
        )
    return badges_map


class AdminAppStatusInputSerializer(StrictSerializerMixin, serializers.Serializer):
    status = serializers.ChoiceField(choices=Application.Status.choices)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class AdminAppNoteInputSerializer(StrictSerializerMixin, serializers.Serializer):
    body = serializers.CharField(min_length=2, max_length=2000)


class AdminAppBulkStatusSerializer(StrictSerializerMixin, serializers.Serializer):
    application_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=100
    )
    status = serializers.ChoiceField(choices=Application.Status.choices)
    note = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class RecruiterNoteOutputSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = RecruiterNote
        fields = ["id", "body", "author_name", "created_at"]
        read_only_fields = fields

    def get_author_name(self, obj: RecruiterNote) -> str:
        return obj.author.full_name if obj.author else "Recruiter"


class AdminApplicationListSerializer(ApplicationListOutputSerializer):
    candidate = serializers.SerializerMethodField()
    match = serializers.SerializerMethodField()

    class Meta(ApplicationListOutputSerializer.Meta):
        fields = [*ApplicationListOutputSerializer.Meta.fields, "candidate", "match"]
        read_only_fields = fields

    def get_candidate(self, obj: Application) -> dict:
        badges_map = self.context.get("badges_map") or {}
        return {
            "id": obj.candidate.id,
            "full_name": obj.candidate.full_name,
            "email": obj.candidate.email,
            "phone": obj.candidate.phone,
            "verified_badges": badges_map.get(obj.candidate_id, []),
        }

    def get_match(self, obj: Application) -> dict | None:
        snapshots = self.context.get("snapshots_map") or {}
        snap = snapshots.get(obj.candidate_id)
        if snap is None:
            return None
        return compute_job_match(obj.job, snap)


class AdminApplicationDetailSerializer(ApplicationDetailOutputSerializer):
    candidate = serializers.SerializerMethodField()
    match = serializers.SerializerMethodField()
    recruiter_notes = RecruiterNoteOutputSerializer(many=True, read_only=True)
    interviews = InterviewOutputSerializer(many=True, read_only=True)
    resume_download = serializers.SerializerMethodField()

    class Meta(ApplicationDetailOutputSerializer.Meta):
        fields = [
            *ApplicationDetailOutputSerializer.Meta.fields,
            "candidate",
            "match",
            "recruiter_notes",
            "interviews",
            "resume_download",
        ]
        read_only_fields = fields

    def get_candidate(self, obj: Application) -> dict:
        badges_map = self.context.get("badges_map") or {}
        return {
            "id": obj.candidate.id,
            "full_name": obj.candidate.full_name,
            "email": obj.candidate.email,
            "phone": obj.candidate.phone,
            "verified_badges": badges_map.get(obj.candidate_id, []),
        }

    def get_match(self, obj: Application) -> dict | None:
        snapshots = self.context.get("snapshots_map") or {}
        snap = snapshots.get(obj.candidate_id)
        if snap is None:
            return None
        return compute_job_match(obj.job, snap)

    def get_resume_download(self, obj: Application) -> dict:
        requester_id = self.context.get("requester_id", 0)
        return generate_signed_resume_url(resume=obj.resume, requester_id=requester_id)


class AdminApplicationListView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], responses={200: AdminApplicationListSerializer(many=True)})
    def get(self, request: Request) -> Response:
        qs = _scoped_apps_qs(request.user)
        job_id = request.query_params.get("job_id")
        if job_id and job_id.isdigit():
            qs = qs.filter(job_id=int(job_id))
        status_param = (request.query_params.get("status") or "").strip()
        if status_param in Application.Status.values:
            qs = qs.filter(status=status_param)
        q = (request.query_params.get("q") or "").strip()
        if q:
            esc = escape_like_wildcards(q)
            qs = qs.filter(
                Q(candidate__full_name__icontains=esc)
                | Q(candidate__email__icontains=esc)
                | Q(job__title__icontains=esc)
            )

        status_counts = dict(qs.values_list("status").annotate(c=Count("id")).values_list("status", "c"))
        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        meta = paginator.get_meta()
        meta["kanban_counts"] = {st: status_counts.get(st, 0) for st, _ in Application.Status.choices}
        cand_ids = [a.candidate_id for a in page]
        ctx = {
            "snapshots_map": build_snapshots_for_users(cand_ids),
            "badges_map": _build_candidate_badges_map(cand_ids),
        }
        return api_response(AdminApplicationListSerializer(page, many=True, context=ctx).data, meta=meta)


class AdminApplicationDetailView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], responses={200: AdminApplicationDetailSerializer})
    def get(self, request: Request, application_id: int) -> Response:
        app = (
            _scoped_apps_qs(request.user)
            .prefetch_related(
                Prefetch(
                    "status_history",
                    queryset=ApplicationStatusHistory.objects.select_related("changed_by"),
                ),
                Prefetch(
                    "screening_answers",
                    queryset=ScreeningAnswer.objects.select_related("question"),
                ),
                Prefetch(
                    "recruiter_notes",
                    queryset=RecruiterNote.objects.select_related("author"),
                ),
                Prefetch(
                    "interviews",
                    queryset=Interview.objects.select_related(
                        "application__job", "application__job__company", "application__candidate", "scheduled_by"
                    ).order_by("scheduled_at", "id"),
                ),
            )
            .filter(pk=application_id)
            .first()
        )
        if app is None:
            raise NotFoundAppError("Application not found.")
        return api_response(
            AdminApplicationDetailSerializer(
                app,
                context={
                    "requester_id": request.user.id,
                    "snapshots_map": build_snapshots_for_users([app.candidate_id]),
                    "badges_map": _build_candidate_badges_map([app.candidate_id]),
                },
            ).data
        )


class AdminApplicationStatusView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], request=AdminAppStatusInputSerializer)
    def post(self, request: Request, application_id: int) -> Response:
        app = _scoped_apps_qs(request.user).filter(pk=application_id).first()
        if app is None:
            raise NotFoundAppError("Application not found.")
        serializer = AdminAppStatusInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = transition_application_status(
            actor=request.user,
            application=app,
            to_status=serializer.validated_data["status"],
            note=serializer.validated_data.get("note", ""),
            request=request._request,
        )
        return api_response({"id": updated.id, "status": updated.status})


class AdminApplicationNoteView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], request=AdminAppNoteInputSerializer, responses={201: RecruiterNoteOutputSerializer})
    def post(self, request: Request, application_id: int) -> Response:
        app = _scoped_apps_qs(request.user).filter(pk=application_id).first()
        if app is None:
            raise NotFoundAppError("Application not found.")
        serializer = AdminAppNoteInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        note = RecruiterNote.objects.create(
            application=app,
            author=request.user,
            body=serializer.validated_data["body"].strip(),
        )
        return api_response(RecruiterNoteOutputSerializer(note).data, status=http_status.HTTP_201_CREATED)


class AdminApplicationBulkStatusView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], request=AdminAppBulkStatusSerializer)
    @transaction.atomic
    def post(self, request: Request) -> Response:
        serializer = AdminAppBulkStatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        target_status = serializer.validated_data["status"]
        note = serializer.validated_data.get("note", "")
        apps = list(
            _scoped_apps_qs(request.user).filter(pk__in=serializer.validated_data["application_ids"])
        )
        updated = 0
        skipped: list[dict] = []
        for app in apps:
            try:
                transition_application_status(
                    actor=request.user,
                    application=app,
                    to_status=target_status,
                    note=note,
                    request=request._request,
                )
                updated += 1
            except ValidationAppError as exc:
                skipped.append({"id": app.id, "reason": exc.message})
        return api_response({"updated": updated, "skipped": skipped})


class _IgnoreFormatParamNegotiation(DefaultContentNegotiation):
    """Allow ?format=csv|xlsx to act as an export parameter instead of DRF renderer override."""

    def select_renderer(self, request, renderers, format_suffix=None):
        return (renderers[0], renderers[0].media_type)


class AdminApplicationExportView(APIView):
    permission_classes = [IsRecruiterOrStaff]
    content_negotiation_class = _IgnoreFormatParamNegotiation

    @extend_schema(tags=["Admin"], summary="Export scoped applications as CSV or XLSX")
    def get(self, request: Request) -> HttpResponse:
        fmt = (request.query_params.get("format") or request.query_params.get("export_format") or "csv").strip().lower()
        if fmt not in {"csv", "xlsx"}:
            raise ValidationAppError("Export format must be 'csv' or 'xlsx'.")

        qs = _scoped_apps_qs(request.user)
        status_param = (request.query_params.get("status") or "").strip()
        if status_param in Application.Status.values:
            qs = qs.filter(status=status_param)
        job_id = request.query_params.get("job_id")
        if job_id and job_id.isdigit():
            qs = qs.filter(job_id=int(job_id))

        headers = [
            "Application ID",
            "Candidate Name",
            "Candidate Email",
            "Phone",
            "Job Title",
            "Company",
            "Status",
            "Expected CTC (LPA)",
            "Notice Period",
            "Applied At",
        ]
        rows = [
            [
                app.id,
                _neutralize_csv_cell(app.candidate.full_name),
                _neutralize_csv_cell(app.candidate.email),
                _neutralize_csv_cell(app.candidate.phone),
                _neutralize_csv_cell(app.job.title),
                _neutralize_csv_cell(app.job.company.name),
                app.status,
                str(app.expected_ctc_lpa or ""),
                app.notice_period_snapshot,
                app.created_at.isoformat(),
            ]
            for app in qs[:5000]
        ]

        if fmt == "csv":
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(headers)
            writer.writerows(rows)
            resp = HttpResponse(buf.getvalue(), content_type="text/csv; charset=utf-8")
            resp["Content-Disposition"] = 'attachment; filename="hirehub_applications.csv"'
        else:
            wb = Workbook()
            ws = wb.active
            ws.title = "Applications"
            ws.append(headers)
            for row in rows:
                ws.append(row)
            out = io.BytesIO()
            wb.save(out)
            resp = HttpResponse(
                out.getvalue(),
                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
            resp["Content-Disposition"] = 'attachment; filename="hirehub_applications.xlsx"'

        resp["X-Content-Type-Options"] = "nosniff"
        resp["Cache-Control"] = "no-store"
        return resp
