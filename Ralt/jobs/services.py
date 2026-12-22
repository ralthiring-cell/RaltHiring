"""Business logic services for jobs, saved jobs, view counters, search history, and alerts."""
from django.db import transaction
from django.db.models import F
from django.shortcuts import get_object_or_404
from rest_framework import status

from accounts.services import record_audit_log
from companies.selectors import get_or_create_employer_profile
from core.choices import ApprovalStatus, JobStatus
from core.exceptions import AppAPIException, CompanyBannedException
from core.utils import unique_slugify

from .models import Job, JobAlert, JobSkill, SavedJob, SearchHistory, Skill


def check_company_job_limit(company) -> None:
    """Raise AppAPIException if the company has reached its plan job_limit."""
    used_count = Job.objects.filter(company=company).count()
    if used_count >= company.job_limit:
        raise AppAPIException(
            detail=(
                f"You have reached your {company.plan_name} plan limit of "
                f"{company.job_limit} job postings. Please upgrade your plan to post more jobs."
            ),
            code="PLAN_JOB_LIMIT_REACHED",
            status_code=status.HTTP_403_FORBIDDEN,
        )


def _sync_job_skills(*, job: Job, skill_names: list[str]) -> None:
    """Resolve or create normalized Skill rows and link them via JobSkill."""
    JobSkill.objects.filter(job=job).delete()
    seen = set()
    to_create = []
    for raw_name in skill_names:
        clean_name = raw_name.strip()
        if not clean_name or clean_name.lower() in seen:
            continue
        seen.add(clean_name.lower())
        skill = Skill.objects.filter(name__iexact=clean_name).first()
        if skill is None:
            skill = Skill.objects.create(
                name=clean_name[:80],
                slug=unique_slugify(Skill, clean_name, max_length=100),
            )
        to_create.append(JobSkill(job=job, skill=skill, is_required=True))
    if to_create:
        JobSkill.objects.bulk_create(to_create)


@transaction.atomic
def create_job(*, employer_user, validated_data: dict, request=None) -> Job:
    """Create a new job posting on behalf of the employer's company."""
    company = get_or_create_employer_profile(employer_user).company
    if company.approval_status == ApprovalStatus.BANNED:
        raise CompanyBannedException()

    check_company_job_limit(company)

    skill_names = validated_data.pop("skills", [])
    requested_status = validated_data.pop("status", JobStatus.ACTIVE)
    if requested_status == JobStatus.DRAFT:
        final_status = JobStatus.DRAFT
        is_approved = False
    elif not company.is_verified:
        final_status = JobStatus.PENDING_REVIEW
        is_approved = False
    else:
        final_status = requested_status
        is_approved = True

    title = validated_data["title"]
    job = Job.objects.create(
        company=company,
        posted_by=employer_user,
        slug=unique_slugify(Job, f"{title}-{company.name}", max_length=190),
        status=final_status,
        is_approved=is_approved,
        **validated_data,
    )
    _sync_job_skills(job=job, skill_names=skill_names)
    record_audit_log(
        action="JOB_CREATED",
        actor=employer_user,
        target_type="Job",
        target_id=job.id,
        request=request,
        metadata={"title": job.title, "status": job.status},
    )
    return job


@transaction.atomic
def update_job(*, job: Job, validated_data: dict, actor, request=None) -> Job:
    """Update an existing job posting and optionally re-sync skills."""
    skill_names = validated_data.pop("skills", None)
    for attr, val in validated_data.items():
        setattr(job, attr, val)
    job.save()
    if skill_names is not None:
        _sync_job_skills(job=job, skill_names=skill_names)
    record_audit_log(
        action="JOB_UPDATED",
        actor=actor,
        target_type="Job",
        target_id=job.id,
        request=request,
    )
    return job


@transaction.atomic
def close_job(*, job: Job, actor, request=None) -> Job:
    """Close an active/draft job posting so no further applications are accepted."""
    job.status = JobStatus.CLOSED
    job.save(update_fields=["status", "updated_at"])
    record_audit_log(
        action="JOB_CLOSED",
        actor=actor,
        target_type="Job",
        target_id=job.id,
        request=request,
    )
    return job


def increment_job_view_count(*, job: Job) -> int:
    """Atomically increment job views_count and return updated count."""
    Job.objects.filter(pk=job.pk).update(views_count=F("views_count") + 1)
    job.refresh_from_db(fields=["views_count"])
    return job.views_count


@transaction.atomic
def save_job_for_user(*, user, job_id: int) -> tuple[SavedJob, bool]:
    """Bookmark an active job for a Job Seeker."""
    job = get_object_or_404(Job, pk=job_id)
    saved, created = SavedJob.objects.get_or_create(user=user, job=job)
    return saved, created


@transaction.atomic
def unsave_job_for_user(*, user, job_id: int) -> bool:
    """Remove a saved job bookmark."""
    deleted_count, _ = SavedJob.objects.filter(user=user, job_id=job_id).delete()
    return deleted_count > 0


@transaction.atomic
def toggle_save_job(*, user, job: Job) -> bool:
    """Toggle saved bookmark state; returns True if now saved, False if removed."""
    existing = SavedJob.objects.filter(user=user, job=job).first()
    if existing:
        existing.delete()
        return False
    SavedJob.objects.create(user=user, job=job)
    return True


def record_search_history(
    *, user, keyword: str, location: str = "", filters: dict | None = None, results_count: int = 0
) -> None:
    """Persist search query analytics when a keyword or location search is executed."""
    clean_kw = (keyword or "").strip()[:150]
    clean_loc = (location or "").strip()[:120]
    if not clean_kw and not clean_loc:
        return
    SearchHistory.objects.create(
        user=user if (user and user.is_authenticated) else None,
        keyword=clean_kw,
        location=clean_loc,
        filters=filters or {},
        results_count=results_count,
    )


@transaction.atomic
def create_job_alert(*, user, validated_data: dict) -> JobAlert:
    return JobAlert.objects.create(user=user, **validated_data)


@transaction.atomic
def moderate_job(
    *, job_id: int, admin_user, is_approved: bool, is_featured: bool | None = None, request=None
) -> Job:
    """Admin approves/rejects or features a job posting."""
    job = get_object_or_404(Job, pk=job_id)
    job.is_approved = is_approved
    if is_approved and job.status == JobStatus.PENDING_REVIEW:
        job.status = JobStatus.ACTIVE
    elif not is_approved and job.status in (JobStatus.ACTIVE, JobStatus.PENDING_REVIEW):
        job.status = JobStatus.CLOSED
    if is_featured is not None:
        job.is_featured = is_featured
    job.save(update_fields=["is_approved", "status", "is_featured", "updated_at"])
    record_audit_log(
        action="JOB_MODERATED",
        actor=admin_user,
        target_type="Job",
        target_id=job.id,
        request=request,
        metadata={"is_approved": is_approved, "is_featured": job.is_featured},
    )
    return job
