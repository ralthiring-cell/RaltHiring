"""Phase 2 Trust & Safety tests: risk scoring, moderation queue, reports/auto-hide, KYC & PII masking."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from companies.models import Company, RecruiterProfile
from core.models import Department, EducationLevel, Industry, Location
from jobs.models import Job
from moderation.models import BlocklistEntry, CompanyKYCDocument, ContentReport, JobModerationReview
from moderation.protection import format_candidate_contact, record_and_enforce_profile_view
from moderation.risk_engine import score_job_risk


@pytest.fixture
def tns_fx(db):
    ind = Industry.objects.create(name="IT Services")
    dept = Department.objects.create(name="Eng")
    edu = EducationLevel.objects.create(name="B.Tech")
    loc = Location.objects.create(city="Pune", state="Maharashtra")

    mod = User.objects.create_user(
        email="mod@tns.demo", password="StrongPassword1!", full_name="Mod One", role=User.Role.MODERATOR
    )
    unverified_co = Company.objects.create(
        name="NewCo", industry=ind, hq_location=loc, website="https://newco.example.com", is_verified=False
    )
    verified_co = Company.objects.create(
        name="TrustedCo", industry=ind, hq_location=loc, is_verified=True, verification_level="kyc_verified"
    )
    rec_new = User.objects.create_user(
        email="hr@newco.example.com", password="StrongPassword1!", full_name="HR New", role=User.Role.RECRUITER
    )
    RecruiterProfile.objects.create(user=rec_new, company=unverified_co)

    seekers = [
        User.objects.create_user(
            email=f"s{i}@tns.demo",
            password="StrongPassword1!",
            full_name=f"Seeker {i}",
            phone=f"+91987654321{i}",
            role=User.Role.JOB_SEEKER,
        )
        for i in range(3)
    ]
    return {
        "ind": ind, "dept": dept, "edu": edu, "loc": loc,
        "mod": mod, "unverified_co": unverified_co, "verified_co": verified_co,
        "rec_new": rec_new, "seekers": seekers,
    }


@pytest.mark.django_db
def test_risk_engine_flags_scam_fees_and_blocklist(tns_fx):
    fx = tns_fx
    BlocklistEntry.objects.create(kind="domain", value="scam-site.xyz", reason="Known phishing")
    scam_job = Job.objects.create(
        company=fx["verified_co"],
        title="Urgent Data Entry",
        description="Pay registration fees via UPI. WhatsApp me on scam-site.xyz or fakehr@gmail.com",
        requirements="None",
        location=fx["loc"], industry=fx["ind"], department=fx["dept"], education=fx["edu"],
        experience_min=0, experience_max=1,
        salary_min_lpa=Decimal("60.00"), salary_max_lpa=Decimal("300.00"),
        status=Job.Status.DRAFT,
    )
    result = score_job_risk(scam_job, persist=True)
    assert result["score"] >= 60
    assert result["level"] == "high"
    assert result["auto_held"] is True
    assert len(result["reasons"]) >= 3


@pytest.mark.django_db
def test_unverified_recruiter_job_queued_and_approved_by_moderator(tns_fx):
    fx = tns_fx
    rec = APIClient()
    rec.force_authenticate(user=fx["rec_new"])
    res = rec.post(
        "/api/v1/admin/jobs/",
        {
            "title": "Backend Engineer",
            "description": "Build scalable Django services and REST APIs.",
            "requirements": "Python, Django, MySQL",
            "location_id": fx["loc"].id,
            "industry_id": fx["ind"].id,
            "department_id": fx["dept"].id,
            "status": "published",
        },
        format="json",
    )
    assert res.status_code == 201
    assert res.data["data"]["status"] == "pending_review"
    job_id = res.data["data"]["id"]
    assert JobModerationReview.objects.filter(job_id=job_id, decision="pending").exists()

    # Moderator sees queue & approves
    mod = APIClient()
    mod.force_authenticate(user=fx["mod"])
    q = mod.get("/api/v1/admin/moderation/jobs/?decision=pending")
    assert q.status_code == 200
    assert any(r["job_id"] == job_id for r in q.data["data"])

    # Recruiter forbidden from approving own job
    assert rec.post(f"/api/v1/admin/moderation/jobs/{job_id}/decide/", {"decision": "approved"}, format="json").status_code == 403

    dec = mod.post(
        f"/api/v1/admin/moderation/jobs/{job_id}/decide/",
        {"decision": "approved", "reason_template": "approved_clean"},
        format="json",
    )
    assert dec.status_code == 200
    assert dec.data["data"]["job_status"] == "published"


@pytest.mark.django_db
def test_reports_auto_hide_threshold_and_appeal(tns_fx):
    fx = tns_fx
    job = Job.objects.create(
        company=fx["verified_co"], title="Live Role", description="desc", requirements="req",
        location=fx["loc"], industry=fx["ind"], department=fx["dept"], education=fx["edu"],
        status=Job.Status.PUBLISHED, published_at=timezone.now(),
        expires_at=timezone.now() + timedelta(days=20),
    )

    with override_settings(REPORT_AUTO_HIDE_THRESHOLD=2):
        c1 = APIClient()
        c1.force_authenticate(user=fx["seekers"][0])
        r1 = c1.post("/api/v1/moderation/reports/", {"target_type": "job", "target_id": job.id, "reason": "scam_fee"}, format="json")
        assert r1.status_code == 201
        assert r1.data["data"]["auto_hidden_triggered"] is False
        # Duplicate report rejected
        assert c1.post("/api/v1/moderation/reports/", {"target_type": "job", "target_id": job.id, "reason": "spam"}, format="json").status_code == 409

        c2 = APIClient()
        c2.force_authenticate(user=fx["seekers"][1])
        r2 = c2.post("/api/v1/moderation/reports/", {"target_type": "job", "target_id": job.id, "reason": "fake_job"}, format="json")
        assert r2.status_code == 201
        assert r2.data["data"]["auto_hidden_triggered"] is True

    job.refresh_from_db()
    assert job.status == Job.Status.PENDING_REVIEW

    # Appeal flow overturned restores published job
    rep_id = r2.data["data"]["id"]
    rec = APIClient()
    rec.force_authenticate(user=fx["rec_new"])
    ap = rec.post(f"/api/v1/moderation/reports/{rep_id}/appeal/", {"message": "Verified legitimate posting."}, format="json")
    assert ap.status_code == 201

    mod = APIClient()
    mod.force_authenticate(user=fx["mod"])
    ov = mod.post(f"/api/v1/admin/appeals/{ap.data['data']['id']}/review/", {"status": "overturned"}, format="json")
    assert ov.status_code == 200
    job.refresh_from_db()
    assert job.status == Job.Status.PUBLISHED


@pytest.mark.django_db
def test_company_kyc_domain_and_doc_verification(tns_fx):
    fx = tns_fx
    rec = APIClient()
    rec.force_authenticate(user=fx["rec_new"])

    # Domain mismatch rejected
    bad = rec.post("/api/v1/admin/kyc/", {"doc_type": "domain_otp", "domain_email": "fake@gmail.com"}, format="json")
    assert bad.status_code == 400

    # Matching corporate domain succeeds
    ok_dom = rec.post("/api/v1/admin/kyc/", {"doc_type": "domain_otp", "domain_email": "hr@newco.example.com"}, format="json")
    assert ok_dom.status_code == 201
    token = ok_dom.data["data"]["verification_token"]
    conf = rec.post("/api/v1/admin/kyc/domain-confirm/", {"token": token}, format="json")
    assert conf.status_code == 200
    assert conf.data["data"]["verification_level"] == "domain_verified"

    # Upload GST doc & moderator approves -> kyc_verified with expiry
    gst_file = SimpleUploadedFile("gst.pdf", b"%PDF-1.4 dummy gst cert", content_type="application/pdf")
    up = rec.post("/api/v1/admin/kyc/", {"doc_type": "gst", "document_number": "27AABCU9603R1ZM", "file": gst_file}, format="multipart")
    assert up.status_code == 201
    kyc_id = up.data["data"]["id"]

    mod = APIClient()
    mod.force_authenticate(user=fx["mod"])
    rev = mod.post(f"/api/v1/admin/kyc/{kyc_id}/review/", {"status": "approved", "valid_days": 365}, format="json")
    assert rev.status_code == 200
    assert rev.data["data"]["verification_level"] == "kyc_verified"
    assert rev.data["data"]["expires_at"] is not None
    assert CompanyKYCDocument.objects.filter(pk=kyc_id, status="approved").exists()


@pytest.mark.django_db
def test_candidate_contact_masking_and_daily_view_cap(tns_fx):
    fx = tns_fx
    cand = fx["seekers"][0]
    masked = format_candidate_contact(viewer=fx["rec_new"], candidate=cand, company_id=fx["unverified_co"].id)
    assert masked["contact_masked"] is True
    assert masked["email"].startswith("s***@")
    assert masked["phone"].endswith("3210") and "*" in masked["phone"]

    # Moderator sees unmasked contact
    staff_view = format_candidate_contact(viewer=fx["mod"], candidate=cand, company_id=fx["unverified_co"].id)
    assert staff_view["contact_masked"] is False
    assert staff_view["email"] == cand.email

    # Daily cap blocks scraping
    with override_settings(RECRUITER_DAILY_PROFILE_VIEW_CAP=2):
        record_and_enforce_profile_view(recruiter=fx["rec_new"], candidate=cand, company=fx["unverified_co"])
        record_and_enforce_profile_view(recruiter=fx["rec_new"], candidate=fx["seekers"][1], company=fx["unverified_co"])
        with pytest.raises(Exception, match="limit"):
            record_and_enforce_profile_view(recruiter=fx["rec_new"], candidate=fx["seekers"][2], company=fx["unverified_co"])
