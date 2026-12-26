"""Phase 6 tests: Admin/Recruiter dashboard, tenant isolation, CRUD, exports, moderation, audit logs."""

from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest
from django.conf import settings
from django.core.files.base import ContentFile
from django.utils import timezone

from accounts.models import User, UserSession
from applications.models import Application
from companies.models import Company, CompanyReview, RecruiterProfile
from core.models import AuditLog, Department, Industry, Location, SiteSetting, Skill
from jobs.models import Job
from profiles.models import JobSeekerProfile, Resume

pytestmark = pytest.mark.django_db


def _login_headers(api_client, email: str, password: str = "StrongPassword123") -> dict[str, str]:
    res = api_client.post(
        "/api/v1/auth/login/", {"email": email, "password": password}, format="json"
    )
    assert res.status_code == 200
    return {"HTTP_AUTHORIZATION": f"Bearer {res.json()['data']['tokens']['access']}"}


@pytest.fixture(autouse=True)
def _cleanup_media():
    yield
    p = Path(settings.PRIVATE_MEDIA_ROOT)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)


@pytest.fixture
def admin_env(seeker_user, recruiter_user, moderator_user, super_admin_user):
    ind = Industry.objects.create(name="IT & Software")
    dept = Department.objects.create(name="Engineering")
    loc = Location.objects.create(city="Bengaluru", state="Karnataka", is_popular=True)
    sk = Skill.objects.create(name="Python", category="backend")
    c_a = Company.objects.create(name="Company Alpha", industry=ind, hq_location=loc, is_verified=True)
    c_b = Company.objects.create(name="Company Beta", industry=ind, hq_location=loc, is_verified=False)

    RecruiterProfile.objects.create(user=recruiter_user, company=c_a, is_company_admin=True)
    job_b = Job.objects.create(
        title="Beta Secret Role",
        company=c_b,
        description="Belongs to Beta only.",
        location=loc,
        industry=ind,
        department=dept,
        status=Job.Status.PUBLISHED,
        published_at=timezone.now(),
    )

    profile = JobSeekerProfile.objects.create(user=seeker_user)
    resume = Resume.objects.create(
        profile=profile,
        title="CV",
        original_filename="cv.pdf",
        file=ContentFile(b"%PDF-1.4\n%%EOF", name="cv.pdf"),
        mime_type="application/pdf",
        file_size_bytes=14,
        sha256_hash="c" * 64,
        is_default=True,
        virus_scan_status=Resume.ScanStatus.CLEAN,
    )
    SiteSetting.objects.create(key="site_name", value="HireHub", value_type="string", is_public=True)
    return {
        "ind": ind,
        "dept": dept,
        "loc": loc,
        "sk": sk,
        "c_a": c_a,
        "c_b": c_b,
        "job_b": job_b,
        "resume": resume,
    }


def test_recruiter_tenant_isolation_jobs_apps_and_exports(
    api_client, seeker_user, recruiter_user, admin_env
) -> None:
    rec_h = _login_headers(api_client, recruiter_user.email)
    seeker_h = _login_headers(api_client, seeker_user.email)

    # Job seeker cannot access admin endpoints
    assert api_client.get("/api/v1/admin/dashboard/", **seeker_h).status_code == 403

    # Recruiter cannot create job for Company B
    bad_company = api_client.post(
        "/api/v1/admin/jobs/",
        {
            "title": "Sneaky Job",
            "company_id": admin_env["c_b"].id,
            "description": "Trying cross-tenant post.",
            "location_id": admin_env["loc"].id,
            "industry_id": admin_env["ind"].id,
            "department_id": admin_env["dept"].id,
        },
        format="json",
        **rec_h,
    )
    assert bad_company.status_code == 403

    # Recruiter creates & publishes job for own company (Company A)
    expires = (timezone.now() + timedelta(days=30)).isoformat()
    create_res = api_client.post(
        "/api/v1/admin/jobs/",
        {
            "title": "Alpha Python Dev",
            "description": "<p>Great role</p><script>x()</script>",
            "location_id": admin_env["loc"].id,
            "industry_id": admin_env["ind"].id,
            "department_id": admin_env["dept"].id,
            "skill_ids": [admin_env["sk"].id],
            "salary_min_lpa": "12.00",
            "salary_max_lpa": "20.00",
            "status": "published",
            "expires_at": expires,
            "screening_questions": [{"question_text": "Notice period?", "question_type": "text"}],
        },
        format="json",
        **rec_h,
    )
    assert create_res.status_code == 201
    job_a_id = create_res.json()["data"]["id"]
    assert "<script" not in create_res.json()["data"]["description"].lower()

    # Recruiter sees ONLY Company A job (NOT Company B's job)
    list_res = api_client.get("/api/v1/admin/jobs/", **rec_h)
    assert [j["id"] for j in list_res.json()["data"]] == [job_a_id]
    assert api_client.get(f"/api/v1/admin/jobs/{admin_env['job_b'].id}/", **rec_h).status_code == 404

    # Duplicate job creates draft clone
    dup = api_client.post(f"/api/v1/admin/jobs/{job_a_id}/duplicate/", **rec_h)
    assert dup.status_code == 201
    assert dup.json()["data"]["status"] == "draft"
    dup_id = dup.json()["data"]["id"]

    # Bulk close
    bulk = api_client.post(
        "/api/v1/admin/jobs/bulk/",
        {"job_ids": [dup_id], "action": "close"},
        format="json",
        **rec_h,
    )
    assert bulk.status_code == 200
    assert bulk.json()["data"]["affected_count"] == 1

    # Application submitted to Job A with formula-injection attempt in full_name
    seeker_user.full_name = "=CMD|' /C calc'!A0"
    seeker_user.save(update_fields=["full_name"])
    app_a = Application.objects.create(
        job_id=job_a_id,
        candidate=seeker_user,
        resume=admin_env["resume"],
        status=Application.Status.APPLIED,
    )

    # Pipeline detail includes signed resume URL + recruiter note + status update
    det = api_client.get(f"/api/v1/admin/applications/{app_a.id}/", **rec_h)
    assert det.status_code == 200
    assert "download_url" in det.json()["data"]["resume_download"]

    note = api_client.post(
        f"/api/v1/admin/applications/{app_a.id}/notes/",
        {"body": "Great Python profile."},
        format="json",
        **rec_h,
    )
    assert note.status_code == 201

    st = api_client.post(
        f"/api/v1/admin/applications/{app_a.id}/status/",
        {"status": "shortlisted", "note": "Moving forward"},
        format="json",
        **rec_h,
    )
    assert st.status_code == 200

    # CSV export neutralizes leading '=' formula injection
    csv_res = api_client.get("/api/v1/admin/applications/export/?format=csv", **rec_h)
    assert csv_res.status_code == 200
    assert "'=CMD" in csv_res.content.decode("utf-8")

    # XLSX export returns real spreadsheet
    xlsx_res = api_client.get("/api/v1/admin/applications/export/?format=xlsx", **rec_h)
    assert xlsx_res.status_code == 200
    assert xlsx_res.content[:2] == b"PK"

    # Recruiter dashboard is strictly company-scoped
    dash = api_client.get("/api/v1/admin/dashboard/?days=7", **rec_h)
    assert dash.status_code == 200
    assert dash.json()["data"]["scope"] == "company"
    assert "total_users" not in dash.json()["data"]["kpis"]


def test_moderator_and_super_admin_controls(
    api_client, seeker_user, moderator_user, super_admin_user, admin_env
) -> None:
    mod_h = _login_headers(api_client, moderator_user.email)
    adm_h = _login_headers(api_client, super_admin_user.email)

    # Review moderation recalculates rating
    rev = CompanyReview.objects.create(
        company=admin_env["c_b"],
        author=seeker_user,
        rating=5,
        title="Great workplace",
        pros="Supportive leadership and growth.",
        cons="Fast release cycles occasionally.",
        status=CompanyReview.Status.PENDING,
    )
    mod_rev = api_client.post(
        f"/api/v1/admin/reviews/{rev.id}/moderate/",
        {"decision": "approve"},
        format="json",
        **mod_h,
    )
    assert mod_rev.status_code == 200
    assert mod_rev.json()["data"]["company_reviews_count"] == 1
    assert mod_rev.json()["data"]["company_avg_rating"] == "5.00"

    # Moderator cannot modify SiteSetting (super_admin only)
    assert api_client.get("/api/v1/admin/settings/", **mod_h).status_code == 403
    upd_set = api_client.patch(
        "/api/v1/admin/settings/", {"site_name": "HireHub India"}, format="json", **adm_h
    )
    assert upd_set.status_code == 200
    assert SiteSetting.objects.get(key="site_name").value == "HireHub India"

    # Moderator cannot block super_admin, CAN block job_seeker (revokes active sessions!)
    assert (
        api_client.post(
            f"/api/v1/admin/users/{super_admin_user.id}/block/",
            {"is_blocked": True},
            format="json",
            **mod_h,
        ).status_code
        == 403
    )
    api_client.post(
        "/api/v1/auth/login/",
        {"email": seeker_user.email, "password": "StrongPassword123"},
        format="json",
    )
    blk = api_client.post(
        f"/api/v1/admin/users/{seeker_user.id}/block/",
        {"is_blocked": True, "reason": "Spam"},
        format="json",
        **mod_h,
    )
    assert blk.status_code == 200
    assert UserSession.objects.filter(user=seeker_user, is_revoked=False).count() == 0

    # Masters & Articles CRUD + Audit log viewer + Date-range report
    m_res = api_client.post(
        "/api/v1/admin/masters/skills/",
        {"name": "GraphQL", "category": "backend"},
        format="json",
        **mod_h,
    )
    assert m_res.status_code == 201

    art_res = api_client.post(
        "/api/v1/admin/articles/",
        {
            "title": "Resume Checklist",
            "category": "Resume Tips",
            "excerpt": "Practical tips.",
            "body": "<p>Clean formatting</p><script>evil()</script>",
            "status": "published",
        },
        format="json",
        **mod_h,
    )
    assert art_res.status_code == 201
    assert "<script" not in art_res.json()["data"]["body"].lower()

    audit_res = api_client.get("/api/v1/admin/audit-logs/", **mod_h)
    assert audit_res.status_code == 200
    assert AuditLog.objects.count() > 0

    rep = api_client.get("/api/v1/admin/reports/", **adm_h)
    assert rep.status_code == 200
    assert rep.json()["data"]["scope"] == "platform"
