"""Tests for Smart Job Match Score, Interview Scheduler (.ics), and Skill Assessments/Badges."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User
from applications.models import Application, Interview
from companies.models import Company, RecruiterProfile
from core.models import Department, EducationLevel, Industry, Location, Skill
from jobs.models import Job, JobSkill
from profiles.assessment_models import AssessmentQuestion, SkillAssessment, VerifiedSkillBadge
from profiles.models import CandidateSkill, JobSeekerProfile, Resume


@pytest.fixture
def feature_fixture(db):
    ind = Industry.objects.create(name="IT & Software")
    dept = Department.objects.create(name="Engineering")
    edu = EducationLevel.objects.create(name="B.Tech")
    loc = Location.objects.create(city="Bengaluru", state="Karnataka")
    py = Skill.objects.create(name="Python")
    dj = Skill.objects.create(name="Django")
    k8s = Skill.objects.create(name="Kubernetes")

    seeker = User.objects.create_user(
        email="seeker@test.demo", password="StrongPassword1!", full_name="Seeker One", role=User.Role.JOB_SEEKER
    )
    other_seeker = User.objects.create_user(
        email="other@test.demo", password="StrongPassword1!", full_name="Other Seeker", role=User.Role.JOB_SEEKER
    )
    recruiter = User.objects.create_user(
        email="hr@test.demo", password="StrongPassword1!", full_name="Recruiter One", role=User.Role.RECRUITER
    )
    company = Company.objects.create(name="Acme Labs", industry=ind, hq_location=loc, is_verified=True)
    RecruiterProfile.objects.create(user=recruiter, company=company)

    profile = JobSeekerProfile.objects.create(
        user=seeker,
        location=loc,
        total_experience_years=Decimal("4.0"),
        expected_ctc_lpa=Decimal("20.00"),
    )
    CandidateSkill.objects.create(profile=profile, skill=py, years_used=Decimal("4.0"))
    CandidateSkill.objects.create(profile=profile, skill=dj, years_used=Decimal("3.0"))
    resume = Resume.objects.create(
        profile=profile,
        title="My CV",
        original_filename="cv.pdf",
        file="resumes/test/cv.pdf",
        mime_type="application/pdf",
        file_size_bytes=1234,
        sha256_hash="a" * 64,
        is_default=True,
    )

    job = Job.objects.create(
        company=company,
        created_by=recruiter,
        title="Python Django Engineer",
        description="Build APIs",
        requirements="Python & Django",
        location=loc,
        industry=ind,
        department=dept,
        education=edu,
        work_mode=Job.WorkMode.HYBRID,
        job_type=Job.JobType.FULL_TIME,
        experience_min=2,
        experience_max=6,
        salary_min_lpa=Decimal("18.00"),
        salary_max_lpa=Decimal("30.00"),
        status=Job.Status.PUBLISHED,
        published_at=timezone.now(),
        expires_at=timezone.now() + timedelta(days=30),
    )
    JobSkill.objects.create(job=job, skill=py, is_required=True)
    JobSkill.objects.create(job=job, skill=dj, is_required=True)
    JobSkill.objects.create(job=job, skill=k8s, is_required=False)

    app = Application.objects.create(
        job=job, candidate=seeker, resume=resume, status=Application.Status.SHORTLISTED
    )

    assessment = SkillAssessment.objects.create(
        skill=py,
        slug="py-quiz",
        title="Python Quiz",
        difficulty=SkillAssessment.Difficulty.INTERMEDIATE,
        duration_minutes=5,
        pass_percentage=50,
    )
    q1 = AssessmentQuestion.objects.create(
        assessment=assessment, prompt="What is len([1,2])?", options=["1", "2", "3", "4"], correct_index=1, display_order=1
    )
    q2 = AssessmentQuestion.objects.create(
        assessment=assessment, prompt="Dict lookup avg?", options=["O(n)", "O(1)", "O(n^2)", "O(log n)"], correct_index=1, display_order=2
    )

    return {
        "seeker": seeker,
        "other_seeker": other_seeker,
        "recruiter": recruiter,
        "job": job,
        "app": app,
        "assessment": assessment,
        "q1": q1,
        "q2": q2,
        "py": py,
    }


@pytest.mark.django_db
def test_smart_job_match_score_and_skill_gap(feature_fixture):
    fx = feature_fixture
    client = APIClient()

    # Guest gets match=None
    guest_res = client.get(f"/api/v1/jobs/{fx['job'].slug}/")
    assert guest_res.status_code == 200
    assert guest_res.data["data"]["match"] is None

    # Authenticated seeker gets weighted score + matched & missing skills
    client.force_authenticate(user=fx["seeker"])
    res = client.get(f"/api/v1/jobs/{fx['job'].slug}/")
    assert res.status_code == 200
    match = res.data["data"]["match"]
    assert match is not None
    assert 75 <= match["score"] <= 95
    assert set(match["matched_skills"]) == {"Python", "Django"}
    assert [m["name"] for m in match["missing_skills"]] == ["Kubernetes"]


@pytest.mark.django_db
def test_skill_assessment_hides_answers_grades_and_awards_badge(feature_fixture):
    fx = feature_fixture
    client = APIClient()
    client.force_authenticate(user=fx["seeker"])

    # Start attempt — MUST NOT leak correct_index
    start = client.post(f"/api/v1/assessments/{fx['assessment'].slug}/start/", {}, format="json")
    assert start.status_code == 201
    attempt_id = start.data["data"]["attempt_id"]
    for q in start.data["data"]["questions"]:
        assert "correct_index" not in q

    # Other seeker cannot submit someone else's attempt (IDOR)
    other_client = APIClient()
    other_client.force_authenticate(user=fx["other_seeker"])
    idor = other_client.post(f"/api/v1/assessments/attempts/{attempt_id}/submit/", {"answers": {}}, format="json")
    assert idor.status_code == 404

    # Submit correct answers -> 100%, passed, badge awarded
    sub = client.post(
        f"/api/v1/assessments/attempts/{attempt_id}/submit/",
        {"answers": {str(fx["q1"].id): 1, str(fx["q2"].id): 1}},
        format="json",
    )
    assert sub.status_code == 200
    assert sub.data["data"]["score_pct"] == 100
    assert sub.data["data"]["passed"] is True
    assert sub.data["data"]["badge_awarded"] is True
    assert VerifiedSkillBadge.objects.filter(user=fx["seeker"], skill=fx["py"]).exists()

    # Double submit rejected
    dup = client.post(f"/api/v1/assessments/attempts/{attempt_id}/submit/", {"answers": {}}, format="json")
    assert dup.status_code == 409

    # Recruiter sees badge + match score on admin applications list
    rec_client = APIClient()
    rec_client.force_authenticate(user=fx["recruiter"])
    alist = rec_client.get("/api/v1/admin/applications/")
    assert alist.status_code == 200
    row = alist.data["data"][0]
    assert row["match"]["score"] >= 75
    assert row["candidate"]["verified_badges"][0]["skill_name"] == "Python"


@pytest.mark.django_db
def test_interview_schedule_rsvp_ics_and_idor(feature_fixture):
    fx = feature_fixture
    rec = APIClient()
    rec.force_authenticate(user=fx["recruiter"])

    when = (timezone.now() + timedelta(days=3)).isoformat()
    sched = rec.post(
        f"/api/v1/admin/applications/{fx['app'].id}/interviews/",
        {
            "round_title": "System Design Round",
            "interview_type": "video",
            "scheduled_at": when,
            "duration_minutes": 60,
            "meeting_link": "https://meet.google.com/abc-defg-hij",
            "interviewer_names": "Priya",
        },
        format="json",
    )
    assert sched.status_code == 201
    intv_id = sched.data["data"]["id"]

    # Auto-transitioned application to interview stage
    fx["app"].refresh_from_db()
    assert fx["app"].status == Application.Status.INTERVIEW

    # Candidate views, downloads .ics, and accepts
    cand = APIClient()
    cand.force_authenticate(user=fx["seeker"])
    lst = cand.get("/api/v1/applications/interviews/")
    assert lst.status_code == 200
    assert len(lst.data["data"]) == 1

    ics = cand.get(f"/api/v1/applications/interviews/{intv_id}/ics/")
    assert ics.status_code == 200
    assert "text/calendar" in ics["Content-Type"]
    body = ics.content.decode("utf-8")
    assert "BEGIN:VCALENDAR" in body and "BEGIN:VEVENT" in body and "System Design Round" in body

    rsvp = cand.post(f"/api/v1/applications/interviews/{intv_id}/respond/", {"response": "accepted"}, format="json")
    assert rsvp.status_code == 200
    assert rsvp.data["data"]["candidate_response"] == Interview.CandidateResponse.ACCEPTED

    # IDOR: unrelated candidate cannot download or RSVP
    other = APIClient()
    other.force_authenticate(user=fx["other_seeker"])
    assert other.get(f"/api/v1/applications/interviews/{intv_id}/ics/").status_code == 404
    assert other.post(f"/api/v1/applications/interviews/{intv_id}/respond/", {"response": "declined"}, format="json").status_code == 404

    # Recruiter reschedules / cancels
    upd = rec.patch(f"/api/v1/admin/interviews/{intv_id}/", {"status": "cancelled"}, format="json")
    assert upd.status_code == 200
    assert upd.data["data"]["status"] == "cancelled"
