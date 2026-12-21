"""Tests for dynamic Candidate Profile SSR views, completion weights, validation, and isolation."""
from io import BytesIO

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
import pytest

from accounts.models import User
from core.choices import UserRole
from profiles.models import Education, JobSeekerProfile, WorkExperience


def _make_png_file(name: str = "avatar.png", size_bytes: int | None = None) -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", (20, 20), color=(37, 99, 235))
    img.save(buf, format="PNG")
    data = buf.getvalue()
    if size_bytes and len(data) < size_bytes:
        data = data + (b"\x00" * (size_bytes - len(data)))
    return SimpleUploadedFile(name, data, content_type="image/png")


@pytest.mark.django_db
class TestDynamicCandidateProfile:
    def test_new_signup_shows_only_signup_data_and_empty_states(self, client):
        # Register a brand-new candidate via API (which also sets Django browser session)
        resp = client.post(
            "/api/v1/auth/register/",
            data={
                "full_name": "Milin Chaware",
                "email": "milin.test@example.com",
                "mobile": "9811223344",
                "password": "Strong@Password9",
                "confirm_password": "Strong@Password9",
                "role": "job_seeker",
                "experience_level": "fresher",
                "terms_accepted": True,
            },
            content_type="application/json",
        )
        assert resp.status_code == 201

        profile_resp = client.get("/candidate/profile/")
        assert profile_resp.status_code == 200
        html = profile_resp.content.decode("utf-8")

        # Real user details & initials present
        assert "Milin Chaware" in html
        assert "milin.test@example.com" in html
        assert "9811223344" in html
        assert "MC" in html

        # No hardcoded demo data anywhere
        for demo in ("Aarav Sharma", "FinEdge Technologies", "VIT University", "Aarav_Sharma_Resume_2025.pdf"):
            assert demo not in html

        # Empty states & Fresher state shown; completion = 20% (basic info only)
        assert "You haven&#x27;t added a summary yet." in html or "You haven't added a summary yet." in html
        assert "No skills added yet." in html
        assert "Fresher" in html
        assert "No education added yet." in html
        assert "No resume uploaded yet." in html
        assert "20%" in html

    def test_profile_completion_math_and_edit_profile_updates(self, client, seeker_user, valid_pdf_file):
        client.force_login(seeker_user)
        profile = JobSeekerProfile.objects.get(user=seeker_user)
        # Fresh fixture user has basic_info (20) + headline (10) = 30
        assert profile.calculate_completion() == 30

        png = _make_png_file()
        edit_resp = client.post(
            "/candidate/profile/edit/",
            {
                "full_name": "Aarav Updated",
                "mobile": "9876543210",
                "current_city": "Pune",
                "state": "Maharashtra",
                "headline": "Senior Python Engineer",
                "experience_level": "experienced",
                "total_experience_years": "4.5",
                "linkedin_url": "https://www.linkedin.com/in/aarav-updated",
                "summary": "Experienced backend engineer building Django & MySQL applications.",
                "skills_input": "Python, Django, MySQL",
                "notice_period": "30_days",
                "photo": png,
            },
        )
        assert edit_resp.status_code == 302
        profile.refresh_from_db()
        # basic (20) + photo (10) + headline (10) + summary (10) + skills (15) = 65
        assert profile.profile_completion == 65
        assert profile.current_city == "Pune"

        # Add Work Experience (+15 -> 80)
        exp_resp = client.post(
            "/candidate/profile/experience/save/",
            {
                "job_title": "Backend Engineer",
                "company_name": "CloudScale",
                "location": "Pune",
                "start_date": "2022-01-15",
                "is_current": "on",
                "description": "Built REST APIs.",
            },
        )
        assert exp_resp.status_code == 302
        profile.refresh_from_db()
        assert profile.profile_completion == 80

        # Add Education (+10 -> 90)
        edu_resp = client.post(
            "/candidate/profile/education/save/",
            {
                "degree": "B.Tech",
                "institution": "COEP Pune",
                "start_year": 2016,
                "end_year": 2020,
                "grade": "8.9 CGPA",
            },
        )
        assert edu_resp.status_code == 302
        profile.refresh_from_db()
        assert profile.profile_completion == 90

        # Upload Resume (+10 -> 100)
        res_resp = client.post(
            "/candidate/resume/",
            {"title": "Backend CV", "file": valid_pdf_file, "is_primary": "on"},
        )
        assert res_resp.status_code == 302
        profile.refresh_from_db()
        assert profile.profile_completion == 100

        # Check rendered profile shows updated values + "Jan 2022 – Present"
        page = client.get("/candidate/profile/").content.decode("utf-8")
        assert "Aarav Updated" in page
        assert "CloudScale" in page
        assert "Jan 2022 – Present" in page
        assert "COEP Pune" in page
        assert "100%" in page

    def test_two_users_never_see_or_modify_each_others_data(
        self, client, seeker_user, second_seeker_user
    ):
        p1 = JobSeekerProfile.objects.get(user=seeker_user)
        p1.summary = "Secret summary belonging strictly to user one."
        p1.save()
        edu1 = Education.objects.create(
            profile=p1, degree="M.Tech", institution="IISc Bengaluru", start_year=2020, end_year=2022
        )
        exp1 = WorkExperience.objects.create(
            profile=p1, job_title="Staff Engineer", company_name="SecretCorp", start_date="2022-02-01", is_current=True
        )

        # Login as second user
        client.force_login(second_seeker_user)
        page2 = client.get("/candidate/profile/").content.decode("utf-8")
        assert "Meera Iyer" in page2
        assert "Secret summary belonging strictly to user one." not in page2
        assert "IISc Bengaluru" not in page2
        assert "SecretCorp" not in page2

        # Second user cannot delete user 1's education or experience
        del_edu = client.post(f"/candidate/profile/education/{edu1.id}/delete/")
        assert del_edu.status_code == 404
        assert Education.objects.filter(pk=edu1.id).exists()

        del_exp = client.post(f"/candidate/profile/experience/{exp1.id}/delete/")
        assert del_exp.status_code == 404
        assert WorkExperience.objects.filter(pk=exp1.id).exists()

    def test_employer_gets_403_on_candidate_profile_and_anonymous_redirects(
        self, client, employer_user
    ):
        # Anonymous redirects to login
        anon = client.get("/candidate/profile/")
        assert anon.status_code == 302
        assert "/login/" in anon.url

        # Employer gets 403 Forbidden
        client.force_login(employer_user)
        assert client.get("/candidate/profile/").status_code == 403
        assert client.get("/candidate/profile/edit/").status_code == 403

    def test_edit_profile_rejects_invalid_inputs_and_fake_photo(self, client, seeker_user):
        client.force_login(seeker_user)
        fake_photo = SimpleUploadedFile("fake.png", b"not-an-image", content_type="image/png")
        resp = client.post(
            "/candidate/profile/edit/",
            {
                "full_name": "Aarav123",
                "mobile": "12345",
                "headline": "x" * 105,
                "summary": "Too short",
                "linkedin_url": "https://evil.example.com/in/aarav",
                "total_experience_years": "75",
                "photo": fake_photo,
            },
        )
        assert resp.status_code == 200
        form = resp.context["form"]
        assert "full_name" in form.errors
        assert "mobile" in form.errors
        assert "headline" in form.errors
        assert "summary" in form.errors
        assert "linkedin_url" in form.errors
        assert "total_experience_years" in form.errors
        assert "photo" in form.errors

        # Logout via POST works
        out = client.post("/logout/")
        assert out.status_code == 302
        assert client.get("/candidate/profile/").status_code == 302
