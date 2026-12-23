"""Business logic services for company profiles, reviews, and moderation."""
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import status

from accounts.services import record_audit_log
from core.choices import ApprovalStatus, CompanyVerificationStatus, JobStatus
from core.exceptions import AppAPIException

from .models import Company, CompanyReview


@transaction.atomic
def update_company_profile(*, company: Company, validated_data: dict, actor, request=None) -> Company:
    """Update an employer's own company details."""
    for field, value in validated_data.items():
        setattr(company, field, value)
    if "about" in validated_data and "description" not in validated_data:
        company.description = company.about
    elif "description" in validated_data and "about" not in validated_data:
        company.about = company.description
    company.save()
    company.recalculate_completion(save=True)
    record_audit_log(
        action="COMPANY_UPDATED",
        actor=actor,
        target_type="Company",
        target_id=company.id,
        request=request,
    )
    return company


@transaction.atomic
def create_company_review(*, company: Company, reviewer, validated_data: dict) -> CompanyReview:
    """Create a review for a company (one per user per company)."""
    existing = CompanyReview.all_objects.filter(company=company, reviewer=reviewer).first()
    if existing and not existing.is_deleted:
        raise AppAPIException(
            detail="You have already submitted a review for this company.",
            code="DUPLICATE_REVIEW",
            status_code=status.HTTP_409_CONFLICT,
        )
    if existing and existing.is_deleted:
        for attr, val in validated_data.items():
            setattr(existing, attr, val)
        existing.is_deleted = False
        existing.deleted_at = None
        existing.save()
        return existing

    try:
        return CompanyReview.objects.create(
            company=company,
            reviewer=reviewer,
            **validated_data,
        )
    except IntegrityError:
        raise AppAPIException(
            detail="You have already submitted a review for this company.",
            code="DUPLICATE_REVIEW",
            status_code=status.HTTP_409_CONFLICT,
        )


@transaction.atomic
def approve_company(*, company_id: int, admin_user, request=None) -> Company:
    """Admin approves and verifies a company."""
    company = get_object_or_404(Company, pk=company_id)
    company.approval_status = ApprovalStatus.APPROVED
    company.is_verified = True
    company.verification_status = CompanyVerificationStatus.VERIFIED
    company.save(update_fields=["approval_status", "is_verified", "verification_status", "updated_at"])
    record_audit_log(
        action="COMPANY_APPROVED",
        actor=admin_user,
        target_type="Company",
        target_id=company.id,
        request=request,
    )
    return company


@transaction.atomic
def ban_company(*, company_id: int, admin_user, reason: str = "", request=None) -> Company:
    """Admin bans a company and closes all its active job postings."""
    from jobs.models import Job

    company = get_object_or_404(Company, pk=company_id)
    company.approval_status = ApprovalStatus.BANNED
    company.is_verified = False
    company.verification_status = CompanyVerificationStatus.REJECTED
    company.save(update_fields=["approval_status", "is_verified", "verification_status", "updated_at"])
    Job.objects.filter(company=company, status=JobStatus.ACTIVE).update(
        status=JobStatus.CLOSED,
        is_approved=False,
    )
    record_audit_log(
        action="COMPANY_BANNED",
        actor=admin_user,
        target_type="Company",
        target_id=company.id,
        request=request,
        metadata={"reason": reason},
    )
    return company
