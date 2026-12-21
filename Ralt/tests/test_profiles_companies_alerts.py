"""Profile completion, companies/reviews, notifications, and Celery job alerts tests."""
from django.core import mail
import pytest
from rest_framework import status

from notifications.tasks import send_daily_job_alert_digest


@pytest.mark.django_db
class TestProfilesCompaniesAlerts:
    def test_profile_crud_and_completion_percentage(
        self, auth_client, valid_pdf_file
    ):
        initial = auth_client.get("/api/v1/profiles/me/")
        assert initial.status_code == status.HTTP_200_OK
        base_score = initial.data["data"]["profile_completion"]

        # Update summary, preferences & skills
        upd = auth_client.patch(
            "/api/v1/profiles/me/",
            {
                "summary": "Experienced Python & Django API engineer.",
                "preferred_roles": "Backend Engineer",
                "skill_names": ["Python", "Django", "MySQL"],
            },
            format="json",
        )
        assert upd.status_code == status.HTTP_200_OK
        assert len(upd.data["data"]["skills"]) == 3

        # Add education & experience
        edu = auth_client.post(
            "/api/v1/profiles/me/education/",
            {
                "degree": "B.Tech",
                "institution": "NIT Trichy",
                "start_year": 2016,
                "end_year": 2020,
            },
            format="json",
        )
        assert edu.status_code == status.HTTP_201_CREATED

        exp = auth_client.post(
            "/api/v1/profiles/me/experience/",
            {
                "job_title": "Software Engineer",
                "company_name": "TechCorp",
                "start_date": "2020-07-01",
                "is_current": True,
            },
            format="json",
        )
        assert exp.status_code == status.HTTP_201_CREATED

        # Upload resume
        res = auth_client.post(
            "/api/v1/profiles/me/resumes/",
            {"title": "Backend Resume", "file": valid_pdf_file},
            format="multipart",
        )
        assert res.status_code == status.HTTP_201_CREATED

        final = auth_client.get("/api/v1/profiles/me/")
        assert final.data["data"]["profile_completion"] == 90
        assert final.data["data"]["profile_completion"] > base_score

    def test_company_list_detail_jobs_and_review(
        self, api_client, auth_client, company, active_job
    ):
        comp_list = api_client.get("/api/v1/companies/")
        assert comp_list.status_code == status.HTTP_200_OK
        assert comp_list.data["data"]["results"][0]["active_jobs_count"] == 1

        comp_jobs = api_client.get(f"/api/v1/companies/{company.slug}/jobs/")
        assert comp_jobs.status_code == status.HTTP_200_OK
        assert comp_jobs.data["data"]["pagination"]["count"] == 1

        rev = auth_client.post(
            f"/api/v1/companies/{company.slug}/reviews/",
            {
                "rating": 5,
                "title": "Great engineering culture",
                "pros": "Smart colleagues and strong mentorship across teams.",
                "cons": "Fast release cadence.",
            },
            format="json",
        )
        assert rev.status_code == status.HTTP_201_CREATED

        # Duplicate review blocked
        rev_dup = auth_client.post(
            f"/api/v1/companies/{company.slug}/reviews/",
            {
                "rating": 4,
                "title": "Second review attempt",
                "pros": "Trying to review twice.",
            },
            format="json",
        )
        assert rev_dup.status_code == status.HTTP_409_CONFLICT

    def test_job_alert_and_daily_celery_digest(
        self, auth_client, seeker_user, active_job
    ):
        alert = auth_client.post(
            "/api/v1/job-alerts/",
            {
                "name": "Python Jobs Bengaluru",
                "keyword": "Python",
                "location": "Bengaluru",
                "frequency": "daily",
            },
            format="json",
        )
        assert alert.status_code == status.HTTP_201_CREATED

        sent = send_daily_job_alert_digest()
        assert sent == 1
        assert len(mail.outbox) == 1
        assert "Python Jobs Bengaluru" in mail.outbox[0].subject

        # Notification created & mark-all-read clears unread badge
        badge_before = auth_client.get("/api/v1/notifications/unread-count/")
        assert badge_before.data["data"]["unread_count"] == 1

        mark_all = auth_client.post("/api/v1/notifications/mark-all-read/")
        assert mark_all.status_code == status.HTTP_200_OK
        assert mark_all.data["data"]["unread_count"] == 0
