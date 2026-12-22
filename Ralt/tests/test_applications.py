"""Application submission, duplicate/closed blocks, withdrawal, and employer ATS tests."""
from django.core import mail
import pytest
from rest_framework import status

from applications.models import Application, ApplicationStatusHistory
from core.choices import ApplicationStatus
from notifications.models import Notification


@pytest.mark.django_db(transaction=True)
class TestApplicationsFlow:
    def test_seeker_applies_with_resume_and_employer_updates_status(
        self, auth_client, employer_client, seeker_user, employer_user, active_job, valid_pdf_file
    ):
        # Apply with multipart resume upload + cover note
        resp = auth_client.post(
            f"/api/v1/jobs/{active_job.id}/apply/",
            {
                "resume_file": valid_pdf_file,
                "cover_note": "5 years building scalable Django APIs.",
                "current_location": "Bengaluru",
            },
            format="multipart",
        )
        assert resp.status_code == status.HTTP_201_CREATED
        assert resp.data["success"] is True
        app_id = resp.data["data"]["id"]
        assert resp.data["data"]["status"] == ApplicationStatus.APPLIED
        assert len(resp.data["data"]["status_history"]) == 1

        active_job.refresh_from_db()
        assert active_job.applications_count == 1

        # Employer received in-app notification + email
        assert Notification.objects.filter(recipient=employer_user).exists()
        assert len(mail.outbox) == 1

        # Duplicate application blocked
        dup = auth_client.post(
            f"/api/v1/jobs/{active_job.id}/apply/",
            {"cover_note": "Applying again"},
            format="json",
        )
        assert dup.status_code == status.HTTP_409_CONFLICT
        assert dup.data["code"] == "DUPLICATE_APPLICATION"

        # Employer views applicants for job
        apps_resp = employer_client.get(f"/api/v1/employer/jobs/{active_job.id}/applicants/")
        assert apps_resp.status_code == status.HTTP_200_OK
        assert apps_resp.data["data"]["pagination"]["count"] == 1

        # Employer updates status -> shortlisted
        mail.outbox.clear()
        status_resp = employer_client.patch(
            f"/api/v1/applications/{app_id}/status/",
            {"status": ApplicationStatus.SHORTLISTED, "note": "Strong Django skills."},
            format="json",
        )
        assert status_resp.status_code == status.HTTP_200_OK
        assert status_resp.data["data"]["status"] == ApplicationStatus.SHORTLISTED
        assert ApplicationStatusHistory.objects.filter(application_id=app_id).count() == 2

        # Seeker received notification + email + unread badge count
        assert Notification.objects.filter(recipient=seeker_user, is_read=False).exists()
        assert len(mail.outbox) == 1

        badge = auth_client.get("/api/v1/notifications/unread-count/")
        assert badge.status_code == status.HTTP_200_OK
        assert badge.data["data"]["unread_count"] >= 1

    def test_cannot_apply_to_closed_or_expired_job(
        self, auth_client, closed_job, expired_job
    ):
        r_closed = auth_client.post(
            "/api/v1/applications/",
            {"job": closed_job.id, "cover_note": "Please consider"},
            format="json",
        )
        assert r_closed.status_code == status.HTTP_400_BAD_REQUEST
        assert r_closed.data["code"] == "JOB_NOT_ACTIVE"

        r_expired = auth_client.post(
            f"/api/v1/jobs/{expired_job.id}/apply/",
            {"cover_note": "Please consider"},
            format="json",
        )
        assert r_expired.status_code == status.HTTP_400_BAD_REQUEST
        assert r_expired.data["code"] == "JOB_NOT_ACTIVE"

    def test_withdraw_application_blocks_further_employer_status_updates(
        self, auth_client, employer_client, active_job, valid_pdf_file
    ):
        r = auth_client.post(
            f"/api/v1/jobs/{active_job.id}/apply/",
            {"cover_note": "Initial application", "resume_file": valid_pdf_file},
            format="multipart",
        )
        app_id = r.data["data"]["id"]

        w = auth_client.post(f"/api/v1/applications/{app_id}/withdraw/")
        assert w.status_code == status.HTTP_200_OK
        assert w.data["data"]["status"] == ApplicationStatus.WITHDRAWN

        # Employer cannot shortlist withdrawn application
        upd = employer_client.patch(
            f"/api/v1/applications/{app_id}/status/",
            {"status": ApplicationStatus.SHORTLISTED},
            format="json",
        )
        assert upd.status_code == status.HTTP_400_BAD_REQUEST
        assert upd.data["code"] == "APPLICATION_WITHDRAWN"
