"""Phase 5 tests: Applications pipeline, screening answers, notifications, HTML emails, job alerts."""

from __future__ import annotations

import shutil
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest
from django.conf import settings
from django.core import mail
from django.core.files.base import ContentFile
from django.utils import timezone

from applications.models import Application, ApplicationStatusHistory
from applications.services import transition_application_status
from companies.models import Company, RecruiterProfile
from core.models import Department, Industry, Location, Skill
from jobs.models import Job, JobAlert, JobSkill, ScreeningQuestion
from jobs.tasks import match_instant_job_alerts_task, send_daily_job_alert_digests_task
from notifications.models import EmailLog, JobAlertDelivery, Notification
from profiles.models import JobSeekerProfile, Resume

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _cleanup_test_media():
    yield
    p = Path(settings.PRIVATE_MEDIA_ROOT)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)


def _login_headers(api_client, email: str, password: str = "StrongPassword123") -> dict[str, str]:
    res = api_client.post(
        "/api/v1/auth/login/", {"email": email, "password": password}, format="json"
    )
    assert res.status_code == 200
    return {"HTTP_AUTHORIZATION": f"Bearer {res.json()['data']['tokens']['access']}"}


@pytest.fixture
def apply_env(seeker_user, second_seeker, recruiter_user):
    now = timezone.now()
    ind = Industry.objects.create(name="IT & Software")
    dept = Department.objects.create(name="Engineering")
    loc = Location.objects.create(city="Bengaluru", state="Karnataka", is_popular=True)
    sk_py = Skill.objects.create(name="Python", category="backend")
    company = Company.objects.create(name="HireHub Partner", industry=ind, hq_location=loc, is_verified=True)
    RecruiterProfile.objects.create(user=recruiter_user, company=company, is_company_admin=True)

    job = Job.objects.create(
        title="Backend Python Lead",
        company=company,
        description="Build reliable distributed systems in Python.",
        location=loc,
        industry=ind,
        department=dept,
        work_mode=Job.WorkMode.HYBRID,
        job_type=Job.JobType.FULL_TIME,
        experience_min=4,
        experience_max=8,
        salary_min_lpa=Decimal("22"),
        salary_max_lpa=Decimal("34"),
        status=Job.Status.PUBLISHED,
        published_at=now - timedelta(hours=2),
        expires_at=now + timedelta(days=20),
    )
    JobSkill.objects.create(job=job, skill=sk_py, is_required=True)
    q1 = ScreeningQuestion.objects.create(
        job=job,
        question_text="What is your notice period in days?",
        question_type="number",
        is_required=True,
    )

    p1 = JobSeekerProfile.objects.create(user=seeker_user)
    r1 = Resume.objects.create(
        profile=p1,
        title="Aarav CV",
        original_filename="aarav.pdf",
        file=ContentFile(b"%PDF-1.4\n%%EOF", name="aarav.pdf"),
        mime_type="application/pdf",
        file_size_bytes=14,
        sha256_hash="a" * 64,
        is_default=True,
        virus_scan_status=Resume.ScanStatus.CLEAN,
    )
    p2 = JobSeekerProfile.objects.create(user=second_seeker)
    r2 = Resume.objects.create(
        profile=p2,
        title="Ananya CV",
        original_filename="ananya.pdf",
        file=ContentFile(b"%PDF-1.4\n%%EOF", name="ananya.pdf"),
        mime_type="application/pdf",
        file_size_bytes=14,
        sha256_hash="b" * 64,
        is_default=True,
        virus_scan_status=Resume.ScanStatus.CLEAN,
    )
    return {"job": job, "q1": q1, "r1": r1, "r2": r2, "company": company}


def test_apply_screening_validation_duplicate_and_idor_resume(
    api_client, seeker_user, recruiter_user, apply_env, django_capture_on_commit_callbacks
) -> None:
    headers = _login_headers(api_client, seeker_user.email)
    job, q1, r1, r2 = apply_env["job"], apply_env["q1"], apply_env["r1"], apply_env["r2"]

    # Cannot apply using another candidate's resume (IDOR protection)
    idor_res = api_client.post(
        "/api/v1/applications/",
        {
            "job_slug": job.slug,
            "resume_id": r2.id,
            "screening_answers": [{"question_id": q1.id, "answer_text": "30"}],
        },
        format="json",
        **headers,
    )
    assert idor_res.status_code == 400

    # Missing required screening question fails
    missing_q = api_client.post(
        "/api/v1/applications/",
        {"job_slug": job.slug, "resume_id": r1.id, "screening_answers": []},
        format="json",
        **headers,
    )
    assert missing_q.status_code == 400

    # Valid apply fires on_commit email + candidate & recruiter notifications
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        ok_res = api_client.post(
            "/api/v1/applications/",
            {
                "job_slug": job.slug,
                "resume_id": r1.id,
                "cover_letter": "<p>Excited to join!</p><script>bad()</script>",
                "screening_answers": [{"question_id": q1.id, "answer_text": "15"}],
            },
            format="json",
            **headers,
        )
    assert ok_res.status_code == 201
    app_data = ok_res.json()["data"]
    assert "<script" not in app_data["cover_letter"].lower()
    assert len(app_data["status_history"]) == 1
    assert len(app_data["screening_answers"]) == 1
    assert len(mail.outbox) == 1
    assert EmailLog.objects.filter(status=EmailLog.Status.SENT).count() == 1
    assert Notification.objects.filter(user=seeker_user).count() == 1
    assert Notification.objects.filter(user=recruiter_user).count() == 1

    # Duplicate apply blocked with 409 CONFLICT
    dup_res = api_client.post(
        "/api/v1/applications/",
        {
            "job_slug": job.slug,
            "resume_id": r1.id,
            "screening_answers": [{"question_id": q1.id, "answer_text": "15"}],
        },
        format="json",
        **headers,
    )
    assert dup_res.status_code == 409

    # Status transition + withdraw + unread notifications flow
    app_obj = Application.objects.get(pk=app_data["id"])
    with django_capture_on_commit_callbacks(execute=True):
        transition_application_status(
            actor=recruiter_user,
            application=app_obj,
            to_status=Application.Status.SHORTLISTED,
            note="Strong Django experience.",
        )
    assert ApplicationStatusHistory.objects.filter(application=app_obj).count() == 2

    # Unread count & mark-all-read
    unread = api_client.get("/api/v1/notifications/unread-count/", **headers)
    assert unread.json()["data"]["unread_count"] == 2
    api_client.post("/api/v1/notifications/read-all/", **headers)
    assert api_client.get("/api/v1/notifications/unread-count/", **headers).json()["data"]["unread_count"] == 0

    # Candidate withdraws
    withdraw = api_client.post(
        f"/api/v1/applications/{app_obj.id}/withdraw/",
        {"reason": "Accepted another offer."},
        format="json",
        **headers,
    )
    assert withdraw.status_code == 200
    assert withdraw.json()["data"]["status"] == "withdrawn"

    # Cannot transition out of terminal withdrawn state
    app_obj.refresh_from_db()
    with pytest.raises(Exception):
        transition_application_status(
            actor=recruiter_user,
            application=app_obj,
            to_status=Application.Status.INTERVIEW,
        )


def test_job_alerts_crud_and_deduped_matching_tasks(
    api_client, seeker_user, apply_env, django_capture_on_commit_callbacks
) -> None:
    headers = _login_headers(api_client, seeker_user.email)
    job = apply_env["job"]

    # Create instant alert
    create_inst = api_client.post(
        "/api/v1/alerts/",
        {
            "name": "Instant Python Hybrid",
            "keywords": "Python",
            "filters": {"work_mode": ["hybrid"]},
            "frequency": "instant",
        },
        format="json",
        **headers,
    )
    assert create_inst.status_code == 201
    alert_id = create_inst.json()["data"]["id"]

    # Match once -> delivers; match twice -> deduped (0 new deliveries!)
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        first = match_instant_job_alerts_task(job.id)
    assert first == {"matched_alerts": 1, "deliveries": 1}
    assert JobAlertDelivery.objects.filter(alert_id=alert_id, job=job).count() == 1
    assert len(mail.outbox) == 1

    second = match_instant_job_alerts_task(job.id)
    assert second == {"matched_alerts": 0, "deliveries": 0}

    # Create daily digest alert & test daily digest task
    JobAlert.objects.create(
        user=seeker_user,
        name="Daily Python Digest",
        keywords="Python",
        frequency=JobAlert.Frequency.DAILY,
    )
    with django_capture_on_commit_callbacks(execute=True):
        daily = send_daily_job_alert_digests_task()
    assert daily["alerts_sent"] == 1
    assert daily["total_jobs_delivered"] == 1

    # Pause & soft delete alert
    patch = api_client.patch(f"/api/v1/alerts/{alert_id}/", {"is_active": False}, format="json", **headers)
    assert patch.status_code == 200
    assert patch.json()["data"]["is_active"] is False

    delete = api_client.delete(f"/api/v1/alerts/{alert_id}/", **headers)
    assert delete.status_code == 200
    assert JobAlert.objects.filter(pk=alert_id).exists() is False
