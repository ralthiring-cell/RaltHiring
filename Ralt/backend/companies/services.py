"""Business services for company rating aggregation and moderated reviews."""

from __future__ import annotations

from decimal import Decimal

from django.db import transaction
from django.db.models import Avg, Count
from django.http import HttpRequest

from accounts.models import User
from companies.models import Company, CompanyReview
from core.exceptions import ConflictAppError
from core.services import record_audit_log
from core.validators import normalize_whitespace, sanitize_html


def recalculate_company_rating(company: Company) -> Company:
    """Recompute avg_rating and reviews_count strictly from approved reviews."""
    agg = CompanyReview.objects.filter(
        company=company, status=CompanyReview.Status.APPROVED
    ).aggregate(avg=Avg("rating"), count=Count("id"))
    company.avg_rating = Decimal(str(round(agg["avg"] or 0, 2))).quantize(Decimal("0.01"))
    company.reviews_count = agg["count"] or 0
    company.save(update_fields=["avg_rating", "reviews_count", "updated_at"])
    return company


@transaction.atomic
def submit_company_review(
    *,
    company: Company,
    author: User,
    rating: int,
    title: str,
    pros: str,
    cons: str,
    employment_role: str = "",
    request: HttpRequest | None = None,
) -> CompanyReview:
    """Create a sanitized company review queued for moderator approval."""
    if CompanyReview.all_objects.filter(company=company, author=author, is_deleted=False).exists():
        raise ConflictAppError("You have already submitted a review for this company.")

    review = CompanyReview.objects.create(
        company=company,
        author=author,
        rating=rating,
        title=normalize_whitespace(title),
        pros=sanitize_html(pros),
        cons=sanitize_html(cons),
        employment_role=normalize_whitespace(employment_role),
        status=CompanyReview.Status.PENDING,
    )
    record_audit_log(
        actor=author,
        action="COMPANY_REVIEW_SUBMITTED",
        entity_type="CompanyReview",
        entity_id=review.id,
        description=f"company={company.slug} rating={rating}",
        request=request,
    )
    return review
