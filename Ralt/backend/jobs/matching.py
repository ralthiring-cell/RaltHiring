"""Deterministic, zero-N+1 Smart Job Match Score & Skill Gap calculator.

Scores how well a job matches a candidate's profile on a 0-100 scale:
- Skills overlap (55 pts): weighted (required skills weigh 1.5x optional)
- Experience fit (20 pts): full score inside [exp_min, exp_max], gentle decay outside
- Location / work mode fit (15 pts): remote or city match = 15, hybrid = 10, else 3
- Salary fit (10 pts): undisclosed or max >= expected CTC = 10, gentle decay if below
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from accounts.models import User
from jobs.models import Job
from profiles.models import JobSeekerProfile


@dataclass(frozen=True)
class CandidateMatchSnapshot:
    """Lightweight preloaded snapshot of a candidate profile (1 query per request)."""

    user_id: int
    skill_names_lower: dict[str, str]  # slug/lower -> canonical name
    skill_ids: frozenset[int]
    experience_years: float
    expected_ctc_lpa: float | None
    location_city: str
    location_slug: str


def load_candidate_snapshot(user: User | None) -> CandidateMatchSnapshot | None:
    """Load a job seeker's match snapshot in a single query. Returns None for guests/non-seekers."""
    if not user or not user.is_authenticated:
        return None
    if getattr(user, "role", None) != User.Role.JOB_SEEKER:
        return None
    profile = (
        JobSeekerProfile.objects.select_related("location")
        .prefetch_related("skill_entries__skill")
        .filter(user=user)
        .first()
    )
    if profile is None:
        return CandidateMatchSnapshot(
            user_id=user.id,
            skill_names_lower={},
            skill_ids=frozenset(),
            experience_years=0.0,
            expected_ctc_lpa=None,
            location_city="",
            location_slug="",
        )
    return build_snapshot_from_profile(profile)


def build_snapshots_for_users(user_ids: list[int]) -> dict[int, CandidateMatchSnapshot]:
    """Batch-load match snapshots for multiple candidates (zero N+1 on recruiter applicant lists)."""
    if not user_ids:
        return {}
    profiles = (
        JobSeekerProfile.objects.select_related("location")
        .prefetch_related("skill_entries__skill")
        .filter(user_id__in=set(user_ids))
    )
    return {profile.user_id: build_snapshot_from_profile(profile) for profile in profiles}


def build_snapshot_from_profile(profile: JobSeekerProfile) -> CandidateMatchSnapshot:
    skill_map: dict[str, str] = {}
    skill_ids: set[int] = set()
    for entry in profile.skill_entries.all():
        skill_ids.add(entry.skill_id)
        skill_map[entry.skill.name.strip().lower()] = entry.skill.name
        skill_map[entry.skill.slug.strip().lower()] = entry.skill.name

    # Also include skills listed inside structured IT skills JSON if present
    for row in (profile.it_skills or []):
        raw_skill = ""
        if isinstance(row, dict):
            raw_skill = str(row.get("skill") or row.get("name") or "")
        elif isinstance(row, str):
            raw_skill = row
        for token in raw_skill.split(","):
            cleaned = token.strip()
            if cleaned and cleaned.lower() not in skill_map:
                skill_map[cleaned.lower()] = cleaned

    city = profile.location.city.strip().lower() if profile.location else ""
    city_slug = profile.location.slug.strip().lower() if profile.location else ""
    expected = float(profile.expected_ctc_lpa) if profile.expected_ctc_lpa is not None else None
    return CandidateMatchSnapshot(
        user_id=profile.user_id,
        skill_names_lower=skill_map,
        skill_ids=frozenset(skill_ids),
        experience_years=float(profile.total_experience_years or 0),
        expected_ctc_lpa=expected,
        location_city=city,
        location_slug=city_slug,
    )


def compute_job_match(
    job: Job,
    snapshot: CandidateMatchSnapshot | None,
) -> dict[str, Any] | None:
    """Compute a deterministic match score, skill gap breakdown, and human-readable reasons."""
    if snapshot is None:
        return None

    skill_links = list(job.skill_links.all())
    matched_skills: list[str] = []
    missing_skills: list[dict[str, Any]] = []
    total_weight = 0.0
    matched_weight = 0.0

    for link in skill_links:
        weight = 1.5 if link.is_required else 1.0
        total_weight += weight
        s_name = link.skill.name
        s_slug = link.skill.slug
        is_hit = (
            link.skill_id in snapshot.skill_ids
            or s_name.strip().lower() in snapshot.skill_names_lower
            or s_slug.strip().lower() in snapshot.skill_names_lower
        )
        if is_hit:
            matched_weight += weight
            matched_skills.append(s_name)
        else:
            missing_skills.append(
                {
                    "name": s_name,
                    "slug": s_slug,
                    "is_required": bool(link.is_required),
                }
            )

    if total_weight > 0:
        skill_score = 55.0 * (matched_weight / total_weight)
    else:
        skill_score = 35.0 if snapshot.skill_ids or snapshot.skill_names_lower else 25.0

    # Experience fit (20 pts)
    exp_min = float(job.experience_min or 0)
    exp_max = float(job.experience_max or exp_min)
    cand_exp = snapshot.experience_years
    reasons: list[str] = []
    if exp_min <= cand_exp <= exp_max:
        exp_score = 20.0
        reasons.append(f"Experience ({cand_exp:g} yrs) fits {job.experience_min}-{job.experience_max} yrs")
    elif cand_exp < exp_min:
        gap = exp_min - cand_exp
        exp_score = max(0.0, 20.0 - gap * 5.0)
        reasons.append(f"{gap:g} yr below preferred minimum ({job.experience_min} yrs)")
    else:
        excess = cand_exp - exp_max
        exp_score = max(6.0, 20.0 - excess * 2.5)
        reasons.append(f"Exceeds max range ({job.experience_max} yrs)")

    # Location / work mode fit (15 pts)
    job_city = job.location.city.strip().lower() if job.location else ""
    job_slug = job.location.slug.strip().lower() if job.location else ""
    if job.work_mode == Job.WorkMode.REMOTE:
        loc_score = 15.0
        reasons.append("Remote role matches any location")
    elif snapshot.location_city and (
        snapshot.location_city == job_city or snapshot.location_slug == job_slug
    ):
        loc_score = 15.0
        reasons.append(f"Location matches {job.location.city}")
    elif job.work_mode == Job.WorkMode.HYBRID:
        loc_score = 9.0
        reasons.append(f"Hybrid in {job.location.city}")
    else:
        loc_score = 4.0

    # Salary fit (10 pts)
    if job.hide_salary or snapshot.expected_ctc_lpa is None or job.salary_max_lpa is None:
        sal_score = 8.0
    else:
        max_lpa = float(job.salary_max_lpa)
        exp_ctc = snapshot.expected_ctc_lpa
        if max_lpa >= exp_ctc:
            sal_score = 10.0
            reasons.append("Salary range meets your expected CTC")
        elif max_lpa > 0:
            ratio = max_lpa / max(exp_ctc, 0.1)
            sal_score = max(0.0, 10.0 * min(1.0, ratio))
            reasons.append("Salary range slightly below expected CTC")
        else:
            sal_score = 5.0

    if skill_links:
        reasons.insert(0, f"{len(matched_skills)} of {len(skill_links)} skills match")

    total = int(round(max(0.0, min(100.0, skill_score + exp_score + loc_score + sal_score))))
    if total >= 80:
        tier = "excellent"
    elif total >= 60:
        tier = "good"
    elif total >= 40:
        tier = "partial"
    else:
        tier = "low"

    return {
        "score": total,
        "tier": tier,
        "matched_skills": matched_skills,
        "missing_skills": missing_skills,
        "reasons": reasons[:4],
    }
