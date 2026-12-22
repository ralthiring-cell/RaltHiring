"""Strict server-side validation, file upload, and XSS sanitization tests."""
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
import pytest
from rest_framework import status


@pytest.mark.django_db
class TestStrictValidation:
    @pytest.mark.parametrize(
        "bad_field,bad_value",
        [
            ("email", "tempuser@mailinator.com"),
            ("email", "not-an-email"),
            ("phone", "5876543210"),
            ("phone", "+919876543210"),
            ("phone", "98765"),
            ("first_name", "A"),
            ("first_name", "Aarav123"),
            ("password", "weakpass"),
            ("password", "password123!"),
            ("password", "PASSWORD123!"),
            ("password", "Password!"),
            ("password", "Password123"),
        ],
    )
    def test_registration_rejects_invalid_fields(self, api_client, bad_field, bad_value):
        payload = {
            "first_name": "Aarav",
            "last_name": "Sharma",
            "email": "valid.user@example.com",
            "phone": "9876543210",
            "password": "Strong@Password1",
            "confirm_password": "Strong@Password1",
        }
        payload[bad_field] = bad_value
        if bad_field == "password":
            payload["confirm_password"] = bad_value

        resp = api_client.post("/api/v1/auth/register/seeker/", payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert resp.data["success"] is False
        assert resp.data["code"] == "VALIDATION_ERROR"
        assert bad_field in resp.data["errors"]

    def test_case_insensitive_duplicate_email_rejected(self, api_client, seeker_user):
        payload = {
            "first_name": "Aarav",
            "last_name": "Sharma",
            "email": seeker_user.email.upper(),
            "phone": "9876543210",
            "password": "Strong@Password1",
            "confirm_password": "Strong@Password1",
        }
        resp = api_client.post("/api/v1/auth/register/seeker/", payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        assert "email" in resp.data["errors"]

    def test_unified_register_blocks_admin_duplicate_mobile_terms_and_name_in_password(
        self, api_client, seeker_user
    ):
        # Admin role blocked, duplicate mobile blocked, terms_accepted=False blocked, password containing name blocked
        bad_payload = {
            "full_name": "Aarav Sharma",
            "email": "new.candidate@example.com",
            "mobile": seeker_user.phone,
            "password": "Aarav@Password1",
            "confirm_password": "Aarav@Password1",
            "role": "admin",
            "terms_accepted": False,
        }
        resp = api_client.post("/api/v1/auth/register/", bad_payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        errors = resp.data["errors"]
        assert "role" in errors
        assert "mobile" in errors
        assert "terms_accepted" in errors

        # Password containing name/email blocked
        bad_pw_payload = {
            "full_name": "Rohan Kapoor",
            "email": "rohan.unique@example.com",
            "mobile": "9876509876",
            "password": "Rohan@Password1",
            "confirm_password": "Rohan@Password1",
            "role": "job_seeker",
            "terms_accepted": True,
        }
        resp2 = api_client.post("/api/v1/auth/register/", bad_pw_payload, format="json")
        assert resp2.status_code == status.HTTP_400_BAD_REQUEST
        assert "password" in resp2.data["errors"]

    def test_job_creation_validation_rules(self, employer_client, category):
        future = (timezone.now() + timedelta(days=15)).isoformat()
        past = (timezone.now() - timedelta(days=1)).isoformat()

        # salary_min > salary_max and experience_min > experience_max and past expires_at
        bad_payload = {
            "title": "Dev",  # too short (< 5 chars)
            "description": "Short",  # too short (< 20 chars)
            "category": category.id,
            "location": "Bengaluru",
            "experience_min": 6,
            "experience_max": 2,
            "salary_min": 30,
            "salary_max": 10,
            "openings": 0,
            "skills": ["Python"],
            "expires_at": past,
        }
        resp = employer_client.post("/api/v1/jobs/", bad_payload, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST
        errors = resp.data["errors"]
        assert "title" in errors
        assert "description" in errors
        assert "openings" in errors
        assert "expires_at" in errors

        # Valid boundaries except salary_min > salary_max
        bad_salary = {
            "title": "Backend Engineer",
            "description": "A detailed backend engineering role building APIs.",
            "category": category.id,
            "location": "Bengaluru",
            "experience_min": 1,
            "experience_max": 3,
            "salary_min": 25,
            "salary_max": 15,
            "openings": 2,
            "skills": ["Python"],
            "expires_at": future,
        }
        resp2 = employer_client.post("/api/v1/jobs/", bad_salary, format="json")
        assert resp2.status_code == status.HTTP_400_BAD_REQUEST
        assert "salary_max" in resp2.data["errors"]

    def test_xss_input_sanitized_on_job_creation(self, employer_client, category):
        future = (timezone.now() + timedelta(days=15)).isoformat()
        payload = {
            "title": "<script>alert(1)</script>Senior Backend Engineer",
            "description": "<img src=x onerror=alert(1)>Build resilient microservices with Django and MySQL.",
            "category": category.id,
            "location": "<b>Bengaluru</b>",
            "experience_min": 2,
            "experience_max": 5,
            "salary_min": 12,
            "salary_max": 24,
            "openings": 2,
            "skills": ["Python", "Django"],
            "expires_at": future,
        }
        resp = employer_client.post("/api/v1/jobs/", payload, format="json")
        assert resp.status_code == status.HTTP_201_CREATED
        data = resp.data["data"]
        assert "<script>" not in data["title"]
        assert "alert(1)" not in data["title"]
        assert "<img" not in data["description"]
        assert data["location"] == "Bengaluru"

    def test_resume_upload_security_checks(self, auth_client, valid_pdf_file, valid_docx_file):
        # 1. Invalid extension (.exe)
        exe = SimpleUploadedFile("malware.exe", b"MZ...", content_type="application/octet-stream")
        r1 = auth_client.post("/api/v1/profiles/me/resumes/", {"file": exe}, format="multipart")
        assert r1.status_code == status.HTTP_400_BAD_REQUEST
        assert "file" in r1.data["errors"]

        # 2. Spoofed PDF magic bytes
        fake_pdf = SimpleUploadedFile("fake.pdf", b"not actually a pdf", content_type="application/pdf")
        r2 = auth_client.post("/api/v1/profiles/me/resumes/", {"file": fake_pdf}, format="multipart")
        assert r2.status_code == status.HTTP_400_BAD_REQUEST
        assert "file" in r2.data["errors"]

        # 3. Oversized > 5 MB
        big_pdf = SimpleUploadedFile(
            "huge.pdf", b"%PDF-1.4\n" + (b"A" * (5 * 1024 * 1024 + 10)), content_type="application/pdf"
        )
        r3 = auth_client.post("/api/v1/profiles/me/resumes/", {"file": big_pdf}, format="multipart")
        assert r3.status_code == status.HTTP_400_BAD_REQUEST

        # 4. Valid PDF accepted
        r4 = auth_client.post(
            "/api/v1/profiles/me/resumes/",
            {"title": "Primary CV", "file": valid_pdf_file},
            format="multipart",
        )
        assert r4.status_code == status.HTTP_201_CREATED
        assert r4.data["data"]["original_filename"] == "resume.pdf"

        # 5. Valid DOCX accepted and replaces previous single resume
        r5 = auth_client.post(
            "/api/v1/profiles/me/resumes/",
            {"title": "Word CV", "file": valid_docx_file},
            format="multipart",
        )
        assert r5.status_code == status.HTTP_201_CREATED
        assert r5.data["message"] == "Resume uploaded. Your previous resume was replaced."
