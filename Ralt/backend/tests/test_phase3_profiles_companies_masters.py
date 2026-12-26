"""Phase 3 tests: Profiles, private signed resumes, parsing hook, companies, reviews, masters."""

from __future__ import annotations

import shutil
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile

from companies.models import Company, CompanyReview
from companies.services import recalculate_company_rating
from core.models import Article, Department, EducationLevel, Industry, Location, Skill
from profiles.models import Resume

pytestmark = pytest.mark.django_db


def _login_headers(api_client, email: str, password: str = "StrongPassword123") -> dict[str, str]:
    res = api_client.post(
        "/api/v1/auth/login/", {"email": email, "password": password}, format="json"
    )
    assert res.status_code == 200
    return {"HTTP_AUTHORIZATION": f"Bearer {res.json()['data']['tokens']['access']}"}


@pytest.fixture
def master_data(db):
    ind = Industry.objects.create(name="IT & Software")
    dept = Department.objects.create(name="Software Engineering")
    loc = Location.objects.create(city="Bengaluru", state="Karnataka", is_popular=True)
    edu = EducationLevel.objects.create(name="B.Tech / B.E.", rank=3)
    py_skill = Skill.objects.create(name="Python", category="backend")
    dj_skill = Skill.objects.create(name="Django", category="backend")
    return {"industry": ind, "department": dept, "location": loc, "edu": edu, "python": py_skill, "django": dj_skill}


@pytest.fixture
def sample_company(master_data) -> Company:
    return Company.objects.create(
        name="RazorPayX Test",
        tagline="Digital payments engineering",
        description="Building fast, reliable payment rails.",
        industry=master_data["industry"],
        hq_location=master_data["location"],
        is_verified=True,
    )


@pytest.fixture(autouse=True)
def _cleanup_test_media():
    yield
    for folder in (settings.PRIVATE_MEDIA_ROOT, settings.MEDIA_ROOT):
        p = Path(folder)
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)


# ---------------------------------------------------------------------------
# Masters & Career Articles
# ---------------------------------------------------------------------------


def test_masters_combined_cache_and_skills_search(api_client, master_data, django_assert_num_queries) -> None:
    first = api_client.get("/api/v1/masters/")
    assert first.status_code == 200
    assert len(first.json()["data"]["industries"]) == 1
    assert len(first.json()["data"]["skills"]) == 2

    # Second call served strictly from cache (0 DB queries!)
    with django_assert_num_queries(0):
        cached = api_client.get("/api/v1/masters/")
        assert cached.status_code == 200

    sk_res = api_client.get("/api/v1/masters/skills/?q=pyt")
    assert sk_res.status_code == 200
    assert [s["name"] for s in sk_res.json()["data"]] == ["Python"]


def test_articles_list_and_detail_increments_views(api_client, super_admin_user) -> None:
    art = Article.objects.create(
        title="Backend Scaling Guide",
        category="Engineering",
        excerpt="Scaling Django + MySQL safely.",
        body="<p>Use composite indexes.</p>",
        author=super_admin_user,
        status=Article.Status.PUBLISHED,
    )
    list_res = api_client.get("/api/v1/articles/")
    assert list_res.status_code == 200
    assert list_res.json()["meta"]["total"] == 1

    det_res = api_client.get(f"/api/v1/articles/{art.slug}/")
    assert det_res.status_code == 200
    assert det_res.json()["data"]["views_count"] == 1


# ---------------------------------------------------------------------------
# Profiles, Completion %, Skills, Education, Experience
# ---------------------------------------------------------------------------


def test_profile_crud_completion_and_xss_sanitization(api_client, seeker_user, recruiter_user, master_data) -> None:
    rec_headers = _login_headers(api_client, recruiter_user.email)
    assert api_client.get("/api/v1/profiles/me/", **rec_headers).status_code == 403

    headers = _login_headers(api_client, seeker_user.email)
    patch_res = api_client.patch(
        "/api/v1/profiles/me/",
        {
            "headline": "  Senior Python Engineer ",
            "summary": "<p>Building APIs</p><script>alert(1)</script>",
            "location_id": master_data["location"].id,
            "total_experience_years": "4.5",
            "expected_ctc_lpa": "24.00",
            "linkedin_url": "https://www.linkedin.com/in/aarav-seeker",
        },
        format="json",
        **headers,
    )
    assert patch_res.status_code == 200
    data = patch_res.json()["data"]
    assert data["headline"] == "Senior Python Engineer"
    assert "<script" not in data["summary"].lower()
    assert data["profile_completion_pct"] == 45  # headline 15 + summary 15 + loc 10 + ctc 5

    # Add skill, education, experience
    sk_res = api_client.post(
        "/api/v1/profiles/me/skills/",
        {"skill_id": master_data["python"].id, "proficiency": "expert", "years_used": "4.0"},
        format="json",
        **headers,
    )
    assert sk_res.status_code == 201

    bad_edu = api_client.post(
        "/api/v1/profiles/me/education/",
        {
            "education_level_id": master_data["edu"].id,
            "institution": "IIT Bombay",
            "start_year": 2022,
            "end_year": 2018,
        },
        format="json",
        **headers,
    )
    assert bad_edu.status_code == 400

    ok_edu = api_client.post(
        "/api/v1/profiles/me/education/",
        {
            "education_level_id": master_data["edu"].id,
            "institution": "IIT Bombay",
            "start_year": 2016,
            "end_year": 2020,
        },
        format="json",
        **headers,
    )
    assert ok_edu.status_code == 201

    ok_exp = api_client.post(
        "/api/v1/profiles/me/experience/",
        {
            "company_name": "Acme India",
            "job_title": "SDE II",
            "start_date": "2021-01-01",
            "is_current": True,
        },
        format="json",
        **headers,
    )
    assert ok_exp.status_code == 201

    profile = api_client.get("/api/v1/profiles/me/", **headers).json()["data"]
    assert profile["profile_completion_pct"] == 75  # +10 skill +10 edu +10 exp


# ---------------------------------------------------------------------------
# Private Resume Upload, Magic Bytes, Virus Hook, Signed Download & IDOR
# ---------------------------------------------------------------------------


def test_private_resume_upload_signed_download_and_security(api_client, seeker_user, second_seeker) -> None:
    headers = _login_headers(api_client, seeker_user.email)
    headers_b = _login_headers(api_client, second_seeker.email)

    # Reject disguised non-PDF file (magic-byte check)
    fake_pdf = SimpleUploadedFile("fake.pdf", b"not actually a pdf file", content_type="application/pdf")
    bad_res = api_client.post("/api/v1/profiles/me/resumes/", {"file": fake_pdf}, format="multipart", **headers)
    assert bad_res.status_code == 400

    # Reject EICAR virus test string
    eicar = SimpleUploadedFile(
        "virus.pdf",
        b"%PDF-1.4\nEICAR-STANDARD-ANTIVIRUS-TEST-FILE\n%%EOF",
        content_type="application/pdf",
    )
    vir_res = api_client.post("/api/v1/profiles/me/resumes/", {"file": eicar}, format="multipart", **headers)
    assert vir_res.status_code == 400

    # Upload valid minimal PDF
    pdf_bytes = (
        b"%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n"
        b"2 0 obj << /Type /Pages /Kids [] /Count 0 >> endobj\n"
        b"trailer << /Root 1 0 R >>\n%%EOF"
    )
    valid_pdf = SimpleUploadedFile("aarav_cv.pdf", pdf_bytes, content_type="application/pdf")
    ok_res = api_client.post(
        "/api/v1/profiles/me/resumes/",
        {"title": "Backend CV", "file": valid_pdf},
        format="multipart",
        **headers,
    )
    assert ok_res.status_code == 201
    resume_id = ok_res.json()["data"]["id"]
    assert ok_res.json()["data"]["is_default"] is True
    assert Resume.objects.get(pk=resume_id).virus_scan_status == Resume.ScanStatus.CLEAN

    # User B cannot request signed URL or delete User A's resume (IDOR protection)
    assert (
        api_client.get(f"/api/v1/profiles/me/resumes/{resume_id}/download-url/", **headers_b).status_code
        == 404
    )
    assert api_client.delete(f"/api/v1/profiles/me/resumes/{resume_id}/", **headers_b).status_code == 404

    # Signed download URL works for valid token and fails for tampered token
    dl_meta = api_client.get(f"/api/v1/profiles/me/resumes/{resume_id}/download-url/", **headers)
    assert dl_meta.status_code == 200
    signed_url = dl_meta.json()["data"]["download_url"]
    dl_res = api_client.get(signed_url)
    assert dl_res.status_code == 200
    assert dl_res["X-Content-Type-Options"] == "nosniff"
    assert dl_res["Cache-Control"] == "private, no-store"

    tampered = parse_qs(urlparse(signed_url).query)["token"][0] + "tampered"
    assert api_client.get(f"/api/v1/profiles/resumes/download/?token={tampered}").status_code == 400


# ---------------------------------------------------------------------------
# Companies & Moderated Reviews
# ---------------------------------------------------------------------------


def test_companies_list_detail_and_moderated_reviews(api_client, seeker_user, sample_company, django_assert_num_queries) -> None:
    list_res = api_client.get("/api/v1/companies/?verified=true&q=Razor")
    assert list_res.status_code == 200
    assert list_res.json()["meta"]["total"] == 1

    with django_assert_num_queries(1):
        det_res = api_client.get(f"/api/v1/companies/{sample_company.slug}/")
        assert det_res.status_code == 200

    # Submit review -> starts pending (hidden from public GET)
    headers = _login_headers(api_client, seeker_user.email)
    rev_res = api_client.post(
        f"/api/v1/companies/{sample_company.slug}/reviews/",
        {
            "rating": 5,
            "title": "Strong engineering culture",
            "pros": "Smart peers, fast shipping, clean architecture.",
            "cons": "Fast pace during quarterly launches.",
            "employment_role": "SDE II",
        },
        format="json",
        **headers,
    )
    assert rev_res.status_code == 201
    assert rev_res.json()["data"]["status"] == "pending"

    # Duplicate review blocked
    dup_res = api_client.post(
        f"/api/v1/companies/{sample_company.slug}/reviews/",
        {
            "rating": 4,
            "title": "Another review title",
            "pros": "Good benefits and learning opportunities.",
            "cons": "Sometimes long sprint planning calls.",
        },
        format="json",
        **headers,
    )
    assert dup_res.status_code == 409

    # Hidden while pending
    pub_before = api_client.get(f"/api/v1/companies/{sample_company.slug}/reviews/")
    assert pub_before.json()["meta"]["total"] == 0

    # Approve and verify rating recalculation
    CompanyReview.objects.filter(company=sample_company).update(status=CompanyReview.Status.APPROVED)
    recalculate_company_rating(sample_company)
    sample_company.refresh_from_db()
    assert float(sample_company.avg_rating) == 5.0
    assert sample_company.reviews_count == 1

    pub_after = api_client.get(f"/api/v1/companies/{sample_company.slug}/reviews/")
    assert pub_after.json()["meta"]["total"] == 1
