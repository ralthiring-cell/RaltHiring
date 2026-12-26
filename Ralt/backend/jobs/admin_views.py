"""Strict serializers and thin views for Admin/Recruiter job CRUD, duplicate, and bulk ops."""

from __future__ import annotations

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status as http_status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from analytics.selectors import get_scoped_company_id
from companies.models import Company
from core.exceptions import ForbiddenAppError, NotFoundAppError, ValidationAppError
from core.models import Department, EducationLevel, Industry, Location, Skill
from core.pagination import StandardPageNumberPagination
from core.permissions import IsRecruiterOrStaff
from core.responses import api_response
from core.services import record_audit_log
from core.validators import (
    StrictSerializerMixin,
    escape_like_wildcards,
    normalize_whitespace,
    sanitize_html,
    validate_future_datetime,
    validate_range_pair,
)
from jobs.models import Job, JobSkill, ScreeningQuestion
from jobs.serializers import JobDetailOutputSerializer
from jobs.services import invalidate_jobs_cache
from jobs.tasks import match_instant_job_alerts_task


class ScreeningQuestionWriteSerializer(StrictSerializerMixin, serializers.Serializer):
    question_text = serializers.CharField(max_length=320)
    question_type = serializers.ChoiceField(
        choices=ScreeningQuestion.QuestionType.choices, default=ScreeningQuestion.QuestionType.TEXT
    )
    options = serializers.ListField(
        child=serializers.CharField(max_length=120), required=False, default=list
    )
    is_required = serializers.BooleanField(default=True)


class AdminJobWriteSerializer(StrictSerializerMixin, serializers.Serializer):
    title = serializers.CharField(max_length=180)
    company_id = serializers.IntegerField(min_value=1, required=False)
    description = serializers.CharField(max_length=15000)
    requirements = serializers.CharField(max_length=10000, required=False, allow_blank=True, default="")
    benefits = serializers.CharField(max_length=5000, required=False, allow_blank=True, default="")
    location_id = serializers.IntegerField(min_value=1)
    industry_id = serializers.IntegerField(min_value=1)
    department_id = serializers.IntegerField(min_value=1)
    education_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    skill_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), required=False, default=list
    )
    work_mode = serializers.ChoiceField(choices=Job.WorkMode.choices, default=Job.WorkMode.HYBRID)
    job_type = serializers.ChoiceField(choices=Job.JobType.choices, default=Job.JobType.FULL_TIME)
    experience_min = serializers.IntegerField(min_value=0, max_value=40, default=0)
    experience_max = serializers.IntegerField(min_value=0, max_value=45, default=2)
    experience_level = serializers.ChoiceField(
        choices=Job.ExperienceLevel.choices, default=Job.ExperienceLevel.JUNIOR
    )
    salary_min_lpa = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    salary_max_lpa = serializers.DecimalField(
        max_digits=7, decimal_places=2, min_value=0, required=False, allow_null=True
    )
    hide_salary = serializers.BooleanField(default=False)
    openings = serializers.IntegerField(min_value=1, max_value=500, default=1)
    is_featured = serializers.BooleanField(default=False)
    is_urgent = serializers.BooleanField(default=False)
    status = serializers.ChoiceField(
        choices=[Job.Status.DRAFT, Job.Status.PUBLISHED, Job.Status.CLOSED],
        default=Job.Status.DRAFT,
    )
    expires_at = serializers.DateTimeField(required=False, allow_null=True)
    screening_questions = ScreeningQuestionWriteSerializer(many=True, required=False, default=list)

    def validate_title(self, value: str) -> str:
        return normalize_whitespace(value)

    def validate(self, attrs: dict) -> dict:
        validate_range_pair(
            attrs.get("experience_min"),
            attrs.get("experience_max"),
            "experience_min",
            "experience_max",
            "Experience",
        )
        validate_range_pair(
            attrs.get("salary_min_lpa"),
            attrs.get("salary_max_lpa"),
            "salary_min_lpa",
            "salary_max_lpa",
            "Salary",
        )
        validate_future_datetime(attrs.get("expires_at"), "expires_at")
        return attrs


class AdminJobBulkSerializer(StrictSerializerMixin, serializers.Serializer):
    job_ids = serializers.ListField(
        child=serializers.IntegerField(min_value=1), min_length=1, max_length=100
    )
    action = serializers.ChoiceField(choices=["publish", "close", "delete"])


class AdminJobOutputSerializer(JobDetailOutputSerializer):
    status = serializers.CharField(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta(JobDetailOutputSerializer.Meta):
        fields = [*JobDetailOutputSerializer.Meta.fields, "status", "status_label", "created_at", "updated_at"]
        read_only_fields = fields


def _sync_company_active_jobs(company_id: int) -> None:
    cnt = Job.objects.filter(company_id=company_id, status=Job.Status.PUBLISHED).count()
    Company.objects.filter(pk=company_id).update(active_jobs_count=cnt)


def _get_scoped_job(user, job_id: int) -> Job:
    company_id = get_scoped_company_id(user)
    qs = Job.objects.select_related(
        "company", "location", "industry", "department", "education"
    ).prefetch_related("skill_links__skill", "screening_questions")
    if company_id is not None:
        qs = qs.filter(company_id=company_id)
    job = qs.filter(pk=job_id).first()
    if job is None:
        raise NotFoundAppError("Job not found.")
    return job


def _validate_job_fks(data: dict, user) -> tuple[Company, Location, Industry, Department, EducationLevel | None]:
    scoped_company_id = get_scoped_company_id(user)
    if scoped_company_id is not None:
        if "company_id" in data and data["company_id"] != scoped_company_id:
            raise ForbiddenAppError("You can only post jobs for your own company.")
        company = Company.objects.filter(pk=scoped_company_id).first()
    else:
        cid = data.get("company_id")
        company = Company.objects.filter(pk=cid).first() if cid else None
    if company is None:
        raise ValidationAppError("Valid company_id is required.")

    location = Location.objects.filter(pk=data["location_id"], is_active=True).first()
    industry = Industry.objects.filter(pk=data["industry_id"], is_active=True).first()
    department = Department.objects.filter(pk=data["department_id"], is_active=True).first()
    if not (location and industry and department):
        raise ValidationAppError("Invalid location, industry, or department selected.")

    education = None
    if data.get("education_id"):
        education = EducationLevel.objects.filter(pk=data["education_id"], is_active=True).first()
        if education is None:
            raise ValidationAppError("Invalid education_id selected.")
    return company, location, industry, department, education


class AdminJobListCreateView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], responses={200: AdminJobOutputSerializer(many=True)})
    def get(self, request: Request) -> Response:
        company_id = get_scoped_company_id(request.user)
        qs = (
            Job.objects.select_related("company", "location", "industry", "department", "education")
            .prefetch_related("skill_links__skill", "screening_questions")
            .order_by("-created_at")
        )
        if company_id is not None:
            qs = qs.filter(company_id=company_id)
        status_param = (request.query_params.get("status") or "").strip()
        if status_param in Job.Status.values:
            qs = qs.filter(status=status_param)
        q = (request.query_params.get("q") or "").strip()
        if q:
            esc = escape_like_wildcards(q)
            qs = qs.filter(Q(title__icontains=esc) | Q(company__name__icontains=esc))

        paginator = StandardPageNumberPagination()
        page = paginator.paginate_queryset(qs, request, view=self)
        return paginator.get_paginated_response(AdminJobOutputSerializer(page, many=True).data)

    @extend_schema(
        tags=["Admin"], request=AdminJobWriteSerializer, responses={201: AdminJobOutputSerializer}
    )
    @transaction.atomic
    def post(self, request: Request) -> Response:
        serializer = AdminJobWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        company, location, industry, department, education = _validate_job_fks(data, request.user)

        job = Job.objects.create(
            title=data["title"],
            company=company,
            created_by=request.user,
            description=sanitize_html(data["description"]),
            requirements=sanitize_html(data.get("requirements", "")),
            benefits=sanitize_html(data.get("benefits", "")),
            location=location,
            industry=industry,
            department=department,
            education=education,
            work_mode=data["work_mode"],
            job_type=data["job_type"],
            experience_min=data["experience_min"],
            experience_max=data["experience_max"],
            experience_level=data["experience_level"],
            salary_min_lpa=data.get("salary_min_lpa"),
            salary_max_lpa=data.get("salary_max_lpa"),
            hide_salary=data["hide_salary"],
            openings=data["openings"],
            is_featured=data["is_featured"] if get_scoped_company_id(request.user) is None else False,
            is_urgent=data["is_urgent"],
            status=data["status"],
            published_at=timezone.now() if data["status"] == Job.Status.PUBLISHED else None,
            expires_at=data.get("expires_at"),
        )

        if data.get("skill_ids"):
            valid_skills = list(Skill.objects.filter(pk__in=data["skill_ids"], is_active=True))
            JobSkill.objects.bulk_create(
                [JobSkill(job=job, skill=s, is_required=True) for s in valid_skills],
                ignore_conflicts=True,
            )

        for idx, q in enumerate(data.get("screening_questions", []), start=1):
            ScreeningQuestion.objects.create(
                job=job,
                question_text=normalize_whitespace(q["question_text"]),
                question_type=q["question_type"],
                options=q.get("options", []),
                is_required=q.get("is_required", True),
                display_order=idx,
            )

        from moderation.services import evaluate_job_on_submit

        risk_info = evaluate_job_on_submit(
            job=job,
            actor=request.user,
            requested_status=data["status"],
            request=request._request,
        )
        _sync_company_active_jobs(company.id)
        invalidate_jobs_cache()
        if job.status == Job.Status.PUBLISHED:
            transaction.on_commit(lambda: match_instant_job_alerts_task.delay(job.id))

        record_audit_log(
            actor=request.user,
            action="JOB_CREATED",
            entity_type="Job",
            entity_id=job.id,
            description=f"title={job.title} status={job.status} risk={risk_info.get('score', 0)}",
            request=request._request,
        )
        fresh = _get_scoped_job(request.user, job.id)
        return api_response(
            AdminJobOutputSerializer(fresh).data,
            meta={"risk": risk_info},
            status=http_status.HTTP_201_CREATED,
        )


class AdminJobDetailView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], responses={200: AdminJobOutputSerializer})
    def get(self, request: Request, job_id: int) -> Response:
        job = _get_scoped_job(request.user, job_id)
        return api_response(AdminJobOutputSerializer(job).data)

    @extend_schema(tags=["Admin"], responses={200: AdminJobOutputSerializer})
    @transaction.atomic
    def patch(self, request: Request, job_id: int) -> Response:
        job = _get_scoped_job(request.user, job_id)
        was_published = job.status == Job.Status.PUBLISHED

        # Allow partial updates using full schema validation after merging current fields
        allowed_fields = {
            "title", "description", "requirements", "benefits", "work_mode", "job_type",
            "experience_min", "experience_max", "experience_level", "salary_min_lpa",
            "salary_max_lpa", "hide_salary", "openings", "is_urgent", "status", "expires_at",
            "location_id", "industry_id", "department_id", "education_id", "skill_ids",
            "is_featured",
        }
        unknown = sorted(set(request.data.keys()) - allowed_fields)
        if unknown:
            raise ValidationAppError(
                "Unknown or disallowed field(s).",
                details=[{"field": f, "message": "Disallowed field."} for f in unknown],
            )

        data = dict(request.data)
        for text_field in ("description", "requirements", "benefits"):
            if text_field in data and data[text_field] is not None:
                data[text_field] = sanitize_html(str(data[text_field]))
        if "title" in data:
            data["title"] = normalize_whitespace(str(data["title"]))
        if "is_featured" in data and get_scoped_company_id(request.user) is not None:
            data.pop("is_featured")
        if "status" in data and data["status"] not in {
            Job.Status.DRAFT, Job.Status.PUBLISHED, Job.Status.CLOSED
        }:
            raise ValidationAppError("Invalid job status.")

        if "skill_ids" in data:
            skill_ids = data.pop("skill_ids") or []
            JobSkill.objects.filter(job=job).delete()
            valid_skills = Skill.objects.filter(pk__in=skill_ids, is_active=True)
            JobSkill.objects.bulk_create([JobSkill(job=job, skill=s) for s in valid_skills])

        for field, value in data.items():
            setattr(job, field, value)

        job.clean()
        if job.status == Job.Status.PUBLISHED and not job.published_at:
            job.published_at = timezone.now()
        job.save()

        _sync_company_active_jobs(job.company_id)
        invalidate_jobs_cache()
        if not was_published and job.status == Job.Status.PUBLISHED:
            transaction.on_commit(lambda: match_instant_job_alerts_task.delay(job.id))

        record_audit_log(
            actor=request.user,
            action="JOB_UPDATED",
            entity_type="Job",
            entity_id=job.id,
            description=f"status={job.status}",
            request=request._request,
        )
        fresh = _get_scoped_job(request.user, job.id)
        return api_response(AdminJobOutputSerializer(fresh).data)

    @extend_schema(tags=["Admin"], summary="Soft delete job")
    @transaction.atomic
    def delete(self, request: Request, job_id: int) -> Response:
        job = _get_scoped_job(request.user, job_id)
        job.delete()
        _sync_company_active_jobs(job.company_id)
        invalidate_jobs_cache()
        record_audit_log(
            actor=request.user,
            action="JOB_DELETED",
            entity_type="Job",
            entity_id=job.id,
            request=request._request,
        )
        return api_response({"deleted": True})


class AdminJobDuplicateView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], responses={201: AdminJobOutputSerializer})
    @transaction.atomic
    def post(self, request: Request, job_id: int) -> Response:
        src = _get_scoped_job(request.user, job_id)
        clone = Job.objects.create(
            title=f"{src.title} (Copy)"[:180],
            company=src.company,
            created_by=request.user,
            description=src.description,
            requirements=src.requirements,
            benefits=src.benefits,
            location=src.location,
            industry=src.industry,
            department=src.department,
            education=src.education,
            work_mode=src.work_mode,
            job_type=src.job_type,
            experience_min=src.experience_min,
            experience_max=src.experience_max,
            experience_level=src.experience_level,
            salary_min_lpa=src.salary_min_lpa,
            salary_max_lpa=src.salary_max_lpa,
            hide_salary=src.hide_salary,
            openings=src.openings,
            is_featured=False,
            is_urgent=src.is_urgent,
            status=Job.Status.DRAFT,
        )
        JobSkill.objects.bulk_create(
            [JobSkill(job=clone, skill_id=l.skill_id, is_required=l.is_required) for l in src.skill_links.all()]
        )
        ScreeningQuestion.objects.bulk_create(
            [
                ScreeningQuestion(
                    job=clone,
                    question_text=q.question_text,
                    question_type=q.question_type,
                    options=q.options,
                    is_required=q.is_required,
                    display_order=q.display_order,
                )
                for q in src.screening_questions.all()
            ]
        )
        record_audit_log(
            actor=request.user,
            action="JOB_DUPLICATED",
            entity_type="Job",
            entity_id=clone.id,
            description=f"source_job={src.id}",
            request=request._request,
        )
        fresh = _get_scoped_job(request.user, clone.id)
        return api_response(AdminJobOutputSerializer(fresh).data, status=http_status.HTTP_201_CREATED)


class AdminJobBulkView(APIView):
    permission_classes = [IsRecruiterOrStaff]

    @extend_schema(tags=["Admin"], request=AdminJobBulkSerializer)
    @transaction.atomic
    def post(self, request: Request) -> Response:
        serializer = AdminJobBulkSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job_ids = serializer.validated_data["job_ids"]
        action = serializer.validated_data["action"]

        company_id = get_scoped_company_id(request.user)
        qs = Job.objects.filter(pk__in=job_ids)
        if company_id is not None:
            qs = qs.filter(company_id=company_id)

        affected_companies = list(qs.values_list("company_id", flat=True).distinct())
        now = timezone.now()
        if action == "publish":
            count = qs.update(status=Job.Status.PUBLISHED, published_at=now, updated_at=now)
        elif action == "close":
            count = qs.update(status=Job.Status.CLOSED, updated_at=now)
        else:
            count, _ = qs.delete()

        for cid in affected_companies:
            _sync_company_active_jobs(cid)
        invalidate_jobs_cache()
        record_audit_log(
            actor=request.user,
            action=f"JOBS_BULK_{action.upper()}",
            entity_type="Job",
            entity_id=",".join(map(str, job_ids))[:64],
            description=f"affected={count}",
            request=request._request,
        )
        return api_response({"action": action, "affected_count": count})
