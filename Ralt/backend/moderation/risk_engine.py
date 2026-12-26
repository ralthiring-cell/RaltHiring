"""Automated risk scoring engine for job postings (scam patterns, duplicates, blocklist, velocity)."""

from __future__ import annotations

import hashlib
import re
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.utils import timezone

from jobs.models import Job
from moderation.models import BlocklistEntry, RiskAssessment

SCAM_PATTERNS: list[tuple[re.Pattern[str], int, str]] = [
    (
        re.compile(r"\b(registration|training|security|joining|processing)\s+(fee|fees|charge|charges|deposit)\b", re.I),
        45,
        "Mentions upfront registration/training/security fee",
    ),
    (
        re.compile(r"\b(pay\s+before|send\s+money|upi\s+payment|refundable\s+deposit)\b", re.I),
        50,
        "Requests money or deposit from candidates",
    ),
    (
        re.compile(r"\bwhatsapp\s*(only|me|no|number)\b", re.I),
        25,
        "Requests WhatsApp-only candidate contact",
    ),
    (
        re.compile(r"\b[a-z0-9._%+-]+@(gmail|yahoo|outlook|hotmail|rediffmail)\.com\b", re.I),
        18,
        "Contains personal email domain inside job description",
    ),
    (
        re.compile(r"\b(earn\s+daily|guaranteed\s+income|part[\s-]*time\s+typing\s+job|no\s+interview\s+direct\s+joining)\b", re.I),
        35,
        "Contains high-risk work-from-home scam phrasing",
    ),
]

TOKEN_RE = re.compile(r"[a-z0-9]+")


def _normalize_tokens(text: str) -> set[str]:
    return {t for t in TOKEN_RE.findall((text or "").lower()) if len(t) > 2}


def compute_fingerprint(title: str, description: str) -> str:
    norm = " ".join(sorted(_normalize_tokens(f"{title} {description[:600]}")))
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def score_job_risk(job: Job, *, persist: bool = True) -> dict[str, Any]:
    """Compute a 0-100 risk score with explainable reasons and optional RiskAssessment record."""
    text = f"{job.title}\n{job.description}\n{job.requirements}\n{job.benefits}"
    lowered = text.lower()
    score = 0
    reasons: list[str] = []

    # 1. Scam keyword / regex checks
    for pattern, points, message in SCAM_PATTERNS:
        if pattern.search(text):
            score += points
            reasons.append(message)

    # 2. Unrealistic salary sanity check
    sal_min = float(job.salary_min_lpa) if job.salary_min_lpa is not None else 0.0
    sal_max = float(job.salary_max_lpa) if job.salary_max_lpa is not None else 0.0
    if sal_max > 250:
        score += 30
        reasons.append(f"Unusually high maximum salary ({sal_max:g} LPA)")
    if (job.experience_max or 0) <= 1 and sal_min >= 50:
        score += 35
        reasons.append("Entry-level role lists unrealistically high minimum salary (>= 50 LPA)")

    # 3. Dynamic blocklist check (domains, phones, keywords, emails)
    for entry in BlocklistEntry.objects.filter(is_active=True):
        val = entry.value.strip().lower()
        if val and val in lowered:
            score += 45
            reasons.append(f"Matches blocklisted {entry.kind}: {entry.value}")

    # 4. Posting velocity check (same company, last 24h)
    since = timezone.now() - timedelta(hours=24)
    recent_count = Job.objects.filter(company_id=job.company_id, created_at__gte=since).exclude(pk=job.pk).count()
    velocity_limit = int(getattr(settings, "JOB_VELOCITY_DAILY_LIMIT", 15))
    if recent_count >= velocity_limit:
        score += 25
        reasons.append(f"High posting velocity ({recent_count} jobs in last 24h)")

    # 5. Near-duplicate detection against last 100 active/pending jobs from same company
    fingerprint = compute_fingerprint(job.title, job.description)
    cand_tokens = _normalize_tokens(f"{job.title} {job.description[:600]}")
    duplicate_of_id: int | None = None
    similar_jobs = (
        Job.objects.filter(company_id=job.company_id)
        .exclude(pk=job.pk)
        .order_by("-created_at")
        .only("id", "title", "description")[:50]
    )
    for other in similar_jobs:
        other_tokens = _normalize_tokens(f"{other.title} {other.description[:600]}")
        sim = _jaccard(cand_tokens, other_tokens)
        if sim >= 0.85:
            score += 25
            duplicate_of_id = other.id
            reasons.append(f"Near-duplicate ({int(sim * 100)}% overlap) of Job #{other.id}")
            break

    final_score = min(100, score)
    hold_threshold = int(getattr(settings, "RISK_HOLD_THRESHOLD", 60))
    level = (
        RiskAssessment.Level.HIGH
        if final_score >= hold_threshold
        else RiskAssessment.Level.MEDIUM
        if final_score >= 30
        else RiskAssessment.Level.LOW
    )
    auto_held = final_score >= hold_threshold

    if persist:
        RiskAssessment.objects.create(
            job=job,
            score=final_score,
            level=level,
            reasons=reasons,
            duplicate_of_job_id=duplicate_of_id,
            auto_held=auto_held,
            fingerprint=fingerprint,
        )

    return {
        "score": final_score,
        "level": level,
        "reasons": reasons,
        "duplicate_of_job_id": duplicate_of_id,
        "auto_held": auto_held,
    }
