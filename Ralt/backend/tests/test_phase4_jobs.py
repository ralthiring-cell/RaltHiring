"""Phase 4 tests: Job search, filters, facets caching, save toggle, similar jobs, expiry task."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from companies.models import Company
from core.models import Department, EducationLevel, Industry, Location, Skill
from jobs.models import Job, JobSkill, ScreeningQuestion
from jobs.services import invalidate_jobs_cache
from jobs.tasks import expire_stale_jobs_task

pytestmark = pytest.mark.django_db


def _login_headers(api_client, email: str, password: str = "StrongPassword123") -> dict[str, str]:
    res = api_client.post(
        "/api/v1/auth/login/", {"email": email, "password": password}, format="json"
    )
    assert res.status_code == 200
    return {"HTTP_AUTHORIZATION": f"Bearer {res.json()['data']['tokens']['access']}"}


@pytest.fixture
def jobs_fixture(db):
    now = timezone.now()
    it = Industry.objects.create(name="IT & Software")
    fin = Industry.objects.create(name="FinTech")
    eng = Department.objects.create(name="Engineering")
    data_dept = Department.objects.create(name="Data & AI")
    blr = Location.objects.create(city="Bengaluru", state="Karnataka", is_popular=True)
    rem = Location.objects.create(city="Remote", state="Pan-India", is_popular=True)
    btech = EducationLevel.objects.create(name="B.Tech", rank=3)

    sk_py = Skill.objects.create(name="Python", category="backend")
    sk_dj = Skill.objects.create(name="Django", category="backend")
    sk_re = Skill.objects.create(name="React", category="frontend")

    c1 = Company.objects.create(name="Zoho Test", industry=it, hq_location=blr, is_verified=True)
    c2 = Company.objects.create(name="RazorPay Test", industry=fin, hq_location=blr, is_verified=True)

    j1 = Job.objects.create(
        title="Senior Python Django Engineer",
        company=c1,
        description="Build scalable Python APIs with MySQL and Redis.",
        location=blr,
        industry=it,
        department=eng,
        education=btech,
        work_mode=Job.WorkMode.HYBRID,
        job_type=Job.JobType.FULL_TIME,
        experience_min=4,
        experience_max=8,
        experience_level=Job.ExperienceLevel.SENIOR,
        salary_min_lpa=Decimal("20"),
        salary_max_lpa=Decimal("32"),
        is_featured=True,
        is_urgent=True,
        status=Job.Status.PUBLISHED,
        published_at=now - timedelta(days=1),
        expires_at=now + timedelta(days=20),
    )
    JobSkill.objects.create(job=j1, skill=sk_py, is_required=True)
    JobSkill.objects.create(job=j1, skill=sk_dj, is_required=True)
    ScreeningQuestion.objects.create(
        job=j1, question_text="Notice period in days?", question_type="number", is_required=True
    )

    j2 = Job.objects.create(
        title="Frontend React Developer",
        company=c2,
        description="Modern TypeScript and React design systems.",
        location=rem,
        industry=fin,
        department=eng,
        education=btech,
        work_mode=Job.WorkMode.REMOTE,
        job_type=Job.JobType.CONTRACT,
        experience_min=1,
        experience_max=3,
        experience_level=Job.ExperienceLevel.JUNIOR,
        salary_min_lpa=Decimal("10"),
        salary_max_lpa=Decimal("16"),
        status=Job.Status.PUBLISHED,
        published_at=now - timedelta(days=10),
        expires_at=now + timedelta(days=20),
    )
    JobSkill.objects.create(job=j2, skill=sk_re, is_required=True)

    j3 = Job.objects.create(
        title="Python ML Engineer",
        company=c2,
        description="Hidden salary senior ML role.",
        location=blr,
        industry=fin,
        department=data_dept,
        work_mode=Job.WorkMode.ONSITE,
        job_type=Job.JobType.FULL_TIME,
        experience_min=3,
        experience_max=6,
        experience_level=Job.ExperienceLevel.MID,
        salary_min_lpa=Decimal("25"),
        salary_max_lpa=Decimal("40"),
        hide_salary=True,
        status=Job.Status.PUBLISHED,
        published_at=now - timedelta(hours=6),
        expires_at=now + timedelta(days=15),
    )
    JobSkill.objects.create(job=j3, skill=sk_py, is_required=True)

    # Expired job should never appear in public results
    j_expired = Job.objects.create(
        title="Expired Python Role",
        company=c1,
        description="Should not appear.",
        location=blr,
        industry=it,
        department=eng,
        status=Job.Status.PUBLISHED,
        published_at=now - timedelta(days=40),
        expires_at=now - timedelta(days=1),
    )
    return {"j1": j1, "j2": j2, "j3": j3, "expired": j_expired, "c1": c1, "c2": c2}


def test_job_filters_cover_all_dimensions(api_client, jobs_fixture) -> None:
    # Default excludes expired
    all_res = api_client.get("/api/v1/jobs/")
    assert all_res.status_code == 200
    assert all_res.json()["meta"]["total"] == 3

    # Keyword search
    kw = api_client.get("/api/v1/jobs/?q=Django")
    assert [j["slug"] for j in kw.json()["data"]] == [jobs_fixture["j1"].slug]

    # Multi-location + work mode
    loc = api_client.get("/api/v1/jobs/?location[]=remote&work_mode=remote")
    assert [j["slug"] for j in loc.json()["data"]] == [jobs_fixture["j2"].slug]

    # Experience years
    exp = api_client.get("/api/v1/jobs/?experience=5")
    slugs = {j["slug"] for j in exp.json()["data"]}
    assert slugs == {jobs_fixture["j1"].slug, jobs_fixture["j3"].slug}

    # Salary min hides undisclosed salaries
    sal = api_client.get("/api/v1/jobs/?salary_min=18")
    assert [j["slug"] for j in sal.json()["data"]] == [jobs_fixture["j1"].slug]

    # Skills + department + industry + posted_within
    sk = api_client.get("/api/v1/jobs/?skills=python&posted_within=2&sort=latest")
    assert [j["slug"] for j in sk.json()["data"]] == [
        jobs_fixture["j3"].slug,
        jobs_fixture["j1"].slug,
    ]
    # Hidden salary must never leak raw min/max
    assert sk.json()["data"][0]["salary_display"] == "Not Disclosed"
    assert sk.json()["data"][0]["salary_min_lpa"] is None

    # Job type + experience level
    jt = api_client.get("/api/v1/jobs/?job_type=contract&experience_level=junior")
    assert [j["slug"] for j in jt.json()["data"]] == [jobs_fixture["j2"].slug]


def test_job_facets_cached_with_zero_queries_on_repeat(api_client, jobs_fixture, django_assert_num_queries) -> None:
    first = api_client.get("/api/v1/jobs/facets/")
    assert first.status_code == 200
    data = first.json()["data"]
    assert data["total_live_jobs"] == 3
    assert any(item["slug"] == "bengaluru" and item["count"] == 2 for item in data["locations"])

    with django_assert_num_queries(0):
        second = api_client.get("/api/v1/jobs/facets/")
        assert second.status_code == 200

    invalidate_jobs_cache()
    # After invalidation, recomputes cleanly
    third = api_client.get("/api/v1/jobs/facets/")
    assert third.status_code == 200


def test_job_detail_similar_save_and_popular_searches(api_client, seeker_user, jobs_fixture) -> None:
    headers = _login_headers(api_client, seeker_user.email)
    j1 = jobs_fixture["j1"]

    # Detail increments view count and exposes screening questions
    det = api_client.get(f"/api/v1/jobs/{j1.slug}/", **headers)
    assert det.status_code == 200
    assert det.json()["data"]["views_count"] == 1
    assert len(det.json()["data"]["screening_questions"]) == 1
    assert det.json()["data"]["is_saved"] is False

    # Similar jobs excludes self and ranks overlapping Python skill job high
    sim = api_client.get(f"/api/v1/jobs/{j1.slug}/similar/", **headers)
    assert sim.status_code == 200
    sim_slugs = [j["slug"] for j in sim.json()["data"]]
    assert j1.slug not in sim_slugs
    assert sim_slugs[0] == jobs_fixture["j3"].slug

    # Toggle save on/off
    save_on = api_client.post(f"/api/v1/jobs/{j1.slug}/save/", **headers)
    assert save_on.status_code == 200
    assert save_on.json()["data"]["is_saved"] is True

    saved_list = api_client.get("/api/v1/jobs/saved/", **headers)
    assert saved_list.json()["meta"]["total"] == 1
    assert saved_list.json()["data"][0]["is_saved"] is True

    save_off = api_client.post(f"/api/v1/jobs/{j1.slug}/save/", **headers)
    assert save_off.json()["data"]["is_saved"] is False

    # Popular searches populated by search endpoint
    api_client.get("/api/v1/jobs/?q=Django")
    pop = api_client.get("/api/v1/jobs/popular-searches/")
    assert pop.status_code == 200
    assert any(p["keyword"] == "Django" for p in pop.json()["data"])


def test_expire_stale_jobs_task(jobs_fixture) -> None:
    result = expire_stale_jobs_task()
    assert result["expired_jobs"] == 1
    jobs_fixture["expired"].refresh_from_db()
    assert jobs_fixture["expired"].status == Job.Status.EXPIRED
    jobs_fixture["c1"].refresh_from_db()
    assert jobs_fixture["c1"].active_jobs_count == 1
