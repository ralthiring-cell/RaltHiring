"""RBAC, cross-tenant ownership isolation, admin moderation, docs, and frontend checks."""
from datetime import timedelta

from django.utils import timezone
import pytest
from rest_framework import status
from rest_framework.test import APIClient

from accounts.services import issue_jwt_tokens
from core.choices import ApprovalStatus, JobStatus


@pytest.mark.django_db
class TestRBACAndSecurity:
    def test_role_boundaries_seeker_cannot_post_employer_cannot_apply(
        self, auth_client, employer_client, category, active_job
    ):
        # Job seeker cannot post a job
        r1 = auth_client.post(
            "/api/v1/jobs/",
            {
                "title": "Unauthorized Job",
                "description": "Job seeker should be forbidden from posting.",
                "category": category.id,
                "location": "Bengaluru",
                "experience_min": 1,
                "experience_max": 3,
                "salary_min": 10,
                "salary_max": 15,
                "openings": 1,
                "skills": ["Python"],
                "expires_at": (timezone.now() + timedelta(days=10)).isoformat(),
            },
            format="json",
        )
        assert r1.status_code == status.HTTP_403_FORBIDDEN

        # Employer cannot apply to a job
        r2 = employer_client.post(
            f"/api/v1/jobs/{active_job.id}/apply/",
            {"cover_note": "Employer trying to apply"},
            format="json",
        )
        assert r2.status_code == status.HTTP_403_FORBIDDEN

    def test_cross_company_employer_isolation(
        self, other_employer_user, auth_client, active_job, valid_pdf_file
    ):
        # Seeker applies to Company A's job
        app_resp = auth_client.post(
            f"/api/v1/jobs/{active_job.id}/apply/",
            {"cover_note": "Application to Company A", "resume_file": valid_pdf_file},
            format="multipart",
        )
        app_id = app_resp.data["data"]["id"]

        # Employer from Company B tries to edit Company A's job or update its applicant
        other_client = APIClient()
        tokens = issue_jwt_tokens(other_employer_user)
        other_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        r_edit = other_client.patch(
            f"/api/v1/jobs/{active_job.id}/",
            {"title": "Hijacked Title"},
            format="json",
        )
        assert r_edit.status_code == status.HTTP_403_FORBIDDEN

        r_app = other_client.patch(
            f"/api/v1/applications/{app_id}/status/",
            {"status": "rejected"},
            format="json",
        )
        assert r_app.status_code == status.HTTP_403_FORBIDDEN

    def test_candidate_isolation_cannot_read_other_candidate_application(
        self, auth_client, second_seeker_user, active_job, valid_pdf_file
    ):
        app_resp = auth_client.post(
            f"/api/v1/jobs/{active_job.id}/apply/",
            {"cover_note": "Private cover note", "resume_file": valid_pdf_file},
            format="multipart",
        )
        app_id = app_resp.data["data"]["id"]

        other_client = APIClient()
        tokens = issue_jwt_tokens(second_seeker_user)
        other_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

        r = other_client.get(f"/api/v1/applications/{app_id}/")
        assert r.status_code == status.HTTP_403_FORBIDDEN

    def test_employer_dashboard_and_admin_moderation_flow(
        self, api_client, employer_client, admin_client, company, active_job, category
    ):
        dash = employer_client.get("/api/v1/employer/dashboard/")
        assert dash.status_code == status.HTTP_200_OK
        assert dash.data["data"]["active_jobs"] == 1

        # Public stats & Admin stats
        pub_stats = api_client.get("/api/v1/stats/platform/")
        assert pub_stats.status_code == status.HTTP_200_OK
        assert pub_stats.data["data"]["total_active_jobs"] >= 1

        adm_stats = admin_client.get("/api/v1/admin/stats/")
        assert adm_stats.status_code == status.HTTP_200_OK

        # Non-admin blocked from admin endpoints
        assert employer_client.get("/api/v1/admin/stats/").status_code == status.HTTP_403_FORBIDDEN

        # Admin bans company -> closes active jobs and blocks posting new jobs
        ban = admin_client.post(
            f"/api/v1/admin/companies/{company.id}/ban/",
            {"reason": "Policy violation"},
            format="json",
        )
        assert ban.status_code == status.HTTP_200_OK
        assert ban.data["data"]["approval_status"] == ApprovalStatus.BANNED

        active_job.refresh_from_db()
        assert active_job.status == JobStatus.CLOSED

        blocked_post = employer_client.post(
            "/api/v1/jobs/",
            {
                "title": "Blocked Job Post",
                "description": "Banned company cannot publish new openings.",
                "category": category.id,
                "location": "Bengaluru",
                "experience_min": 1,
                "experience_max": 3,
                "salary_min": 10,
                "salary_max": 18,
                "openings": 1,
                "skills": ["Python"],
                "expires_at": (timezone.now() + timedelta(days=10)).isoformat(),
            },
            format="json",
        )
        assert blocked_post.status_code == status.HTTP_403_FORBIDDEN
        assert blocked_post.data["code"] == "COMPANY_BANNED"

        # Admin re-approves company
        approve = admin_client.post(f"/api/v1/admin/companies/{company.id}/approve/")
        assert approve.status_code == status.HTTP_200_OK
        assert approve.data["data"]["approval_status"] == ApprovalStatus.APPROVED
        assert approve.data["data"]["is_verified"] is True

    def test_swagger_docs_and_frontend_homepage_accessible(self, client):
        assert client.get("/").status_code == 200
        assert client.get("/api/schema/").status_code == 200
        assert client.get("/api/docs/").status_code == 200
