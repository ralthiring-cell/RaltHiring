"""Comprehensive pytest-django tests for dynamic Employer Portal, Company Profile, Match %, Auth/Logout, and Isolation."""
from datetime import timedelta
from io import BytesIO
import json
import re

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.utils import timezone
from PIL import Image
import pytest

from accounts.models import User
from applications.models import Application, ApplicationStatusHistory
from companies.models import Company, EmployerProfile
from core.choices import ApplicationStatus, JobStatus, UserRole
from jobs.models import Job, JobSkill, Skill
from notifications.models import Notification
from profiles.models import Education, JobSeekerProfile


def _make_png(name: str = "logo.png") -> SimpleUploadedFile:
    buf = BytesIO()
    img = Image.new("RGB", (40, 40), color=(26, 107, 240))
    img.save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@pytest.mark.django_db
class TestDynamicEmployerPortal:
    def test_new_employer_signup_shows_only_signup_data_and_empty_states(self, client):
        resp = client.post(
            "/api/v1/auth/register/",
            data={
                "full_name": "Kavita Deshmukh",
                "email": "kavita@zenithrobotics.in",
                "mobile": "9822334455",
                "password": "Strong@Password9",
                "confirm_password": "Strong@Password9",
                "role": "employer",
                "company_name": "Zenith Robotics",
                "designation": "Head of People",
                "terms_accepted": True,
            },
            content_type="application/json",
        )
        assert resp.status_code == 201

        dash = client.get("/employer/dashboard/")
        assert dash.status_code == 200
        html = dash.content.decode("utf-8")

        # Real signup data present
        assert "Kavita Deshmukh" in html
        assert "Zenith Robotics" in html
        assert "KD" in html
        assert "Free plan" in html
        assert "0 of 3 jobs used" in html

        # Zero hardcoded demo strings
        for demo in ("Priya Nair", "Infosys", "Rohan Mehta", "Growth plan", "+2 this month", "+18% this week"):
            assert demo not in html

        # Empty states & 20% initial completion banner
        assert "Post your first job to see analytics" in html
        assert "No applicants yet" in html
        assert "You haven&#x27;t posted any job yet" in html or "You haven't posted any job yet" in html
        assert "20%" in html

        # Company profile view shows only signup info and 20% completion
        prof = client.get("/employer/company/")
        assert prof.status_code == 200
        prof_html = prof.content.decode("utf-8")
        assert "Zenith Robotics" in prof_html
        assert "Head of People" in prof_html
        assert "20%" in prof_html
        assert "Add a company logo to gain 10%" in prof_html

    def test_company_completion_math_and_strict_validation(self, client, category):
        client.post(
            "/api/v1/auth/register/",
            data={
                "full_name": "Arjun Mehta",
                "email": "arjun@meridianlabs.in",
                "mobile": "9845012345",
                "password": "Strong@Password9",
                "confirm_password": "Strong@Password9",
                "role": "employer",
                "company_name": "Meridian Labs",
                "designation": "Founder",
                "terms_accepted": True,
            },
            content_type="application/json",
        )
        user = User.objects.get(email="arjun@meridianlabs.in")
        company = user.employer_profile.company
        assert company.calculate_completion() == 20

        # Invalid edits rejected and completion stays 20%
        bad_resp = client.post(
            "/employer/company/edit/",
            {
                "name": "Meridian Labs",
                "designation": "Founder",
                "website": "not-a-url",
                "linkedin_url": "https://www.linkedin.com/in/not-company",
                "about": "   too short   ",
                "founded_year": "1850",
                "contact_phone": "12345",
                "gstin": "27AAPFU0939F1Z0",  # bad checksum
                "logo": SimpleUploadedFile("bad.png", b"not-an-image", content_type="image/png"),
            },
        )
        assert bad_resp.status_code == 200
        form = bad_resp.context["form"]
        for field in ("website", "linkedin_url", "about", "founded_year", "contact_phone", "gstin", "logo"):
            assert field in form.errors
        company.refresh_from_db()
        assert company.profile_completion == 20

        # Valid complete company edit (with domain mismatch warning, not error)
        good_resp = client.post(
            "/employer/company/edit/",
            {
                "name": "Meridian Labs",
                "designation": "Founder",
                "industry": "IT & Software",
                "company_size": "11-50",
                "founded_year": "2021",
                "website": "https://meridianlabs.in",
                "linkedin_url": "https://www.linkedin.com/company/meridian-labs",
                "headquarters": "Bengaluru",
                "city": "Bengaluru",
                "state": "Karnataka",
                "address": "100 Feet Road, Indiranagar, Bengaluru",
                "contact_email": "hr@gmail.com",
                "contact_phone": "9845012345",
                "gstin": "27AAPFU0939F1ZV",
                "about": "Meridian Labs builds reliable cloud developer infrastructure and observability tools for engineering teams.",
                "logo": _make_png(),
            },
            follow=True,
        )
        assert good_resp.status_code == 200
        company.refresh_from_db()
        # 20 (signup) + 10 (logo) + 10 (website) + 5 (industry) + 5 (size) + 15 (about)
        # + 10 (hq) + 5 (linkedin) + 5 (contact_email) = 85%
        assert company.profile_completion == 85
        assert re.fullmatch(r"[0-9a-f]{32}\.png", company.logo.name.split("/")[-1])
        # Warning shown for mismatched contact_email domain
        assert "does not match your website domain" in good_resp.content.decode("utf-8")

        # Verify email (+5 -> 90%)
        user.is_email_verified = True
        user.save(update_fields=["is_email_verified", "updated_at"])
        company.refresh_from_db()
        assert company.profile_completion == 90

        # Post first job (+10 -> 100%); unverified company goes to pending_review
        future_date = (timezone.localdate() + timedelta(days=20)).isoformat()
        post_resp = client.post(
            "/employer/post-job/",
            {
                "title": "Platform Engineer",
                "category": category.id,
                "department": "Engineering",
                "job_type": "full-time",
                "work_mode": "hybrid",
                "openings": "2",
                "location": "Bengaluru",
                "experience_min": "2",
                "experience_max": "5",
                "salary_min": "14",
                "salary_max": "24",
                "currency": "INR",
                "education_requirement": "Bachelor's Degree",
                "description": "Build and scale cloud platform services using Python, Django, Kubernetes, and MySQL.",
                "skills_input": "Python, Django, MySQL",
                "expires_date": future_date,
                "submit_action": "publish",
            },
        )
        assert post_resp.status_code == 302
        company.refresh_from_db()
        assert company.profile_completion == 100
        job = Job.objects.get(company=company)
        assert job.status == JobStatus.PENDING_REVIEW
        assert job.is_approved is False

    def test_two_employers_isolated_and_candidate_gets_403(
        self, client, employer_user, other_employer_user, seeker_user, active_job, second_company, category
    ):
        # Create job + applicant for Company A only
        Application.objects.create(
            job=active_job,
            applicant=seeker_user,
            status=ApplicationStatus.APPLIED,
            match_score=85,
        )
        # Create a job for Company B
        job_b = Job.objects.create(
            title="Secret Company B Role",
            slug="secret-company-b-role",
            description="Only Beta Cloud Systems should see this role and its applicants.",
            company=second_company,
            posted_by=other_employer_user,
            category=category,
            location="Hyderabad",
            experience_min=1,
            experience_max=3,
            salary_min=8,
            salary_max=14,
            openings=1,
            status=JobStatus.ACTIVE,
            is_approved=True,
            expires_at=timezone.now() + timedelta(days=15),
        )

        # Employer B dashboard & pages never contain Company A's data
        client.force_login(other_employer_user)
        dash_b = client.get("/employer/dashboard/").content.decode("utf-8")
        assert "Beta Cloud Systems" in dash_b
        assert "Senior Python Backend Engineer" not in dash_b
        assert "Aarav Sharma" not in dash_b

        # Employer B cannot edit Company A's job or view Company A's applicant
        assert client.get(f"/employer/edit-job/{active_job.id}/").status_code == 404
        app_a = Application.objects.get(job=active_job)
        assert client.get(f"/employer/applicants/{app_a.id}/").status_code == 404

        # Candidate gets 403 on all employer views
        client.force_login(seeker_user)
        for path in (
            "/employer/dashboard/",
            "/employer/company/",
            "/employer/company/edit/",
            "/employer/post-job/",
            "/employer/manage-jobs/",
            "/employer/applicants/",
            f"/employer/edit-job/{job_b.id}/",
        ):
            assert client.get(path).status_code == 403

        # Anonymous redirects to login
        client.logout()
        anon = client.get("/employer/dashboard/")
        assert anon.status_code == 302
        assert "/login/" in anon.url

    def test_login_role_mismatch_and_logout_message_only_on_login_page(
        self, client, employer_user, seeker_user
    ):
        # Role mismatch via API login
        r_mismatch = client.post(
            "/api/v1/auth/login/",
            data={
                "identifier": seeker_user.email,
                "password": "Strong@Password1",
                "role": "employer",
            },
            content_type="application/json",
        )
        assert r_mismatch.status_code == 401
        assert "No employer account found with these details." in r_mismatch.json()["message"]

        # Role mismatch via SSR login form
        r_ssr = client.post(
            "/login/",
            {
                "identifier": employer_user.email,
                "password": "Strong@Password1",
                "role": "candidate",
            },
        )
        assert r_ssr.status_code == 401
        assert "No candidate account found with these details." in r_ssr.content.decode("utf-8")

        # Valid employer login
        login_ok = client.post(
            "/api/v1/auth/login/",
            data={
                "identifier": employer_user.email,
                "password": "Strong@Password1",
                "role": "employer",
            },
            content_type="application/json",
        )
        assert login_ok.status_code == 200

        # Logout via POST -> redirects to /login/ and shows message on login page
        out = client.post("/logout/", follow=True)
        assert out.request["PATH_INFO"] == "/login/"
        assert "You have been logged out." in out.content.decode("utf-8")

        # Log back in -> stale logout message must NOT appear on dashboard
        client.post(
            "/api/v1/auth/login/",
            data={
                "identifier": employer_user.email,
                "password": "Strong@Password1",
                "role": "employer",
            },
            content_type="application/json",
        )
        dash = client.get("/employer/dashboard/").content.decode("utf-8")
        assert "You have been logged out." not in dash

        # GET /logout/ not allowed (405)
        assert client.get("/logout/").status_code == 405

        # Unconfigured OAuth buttons show disabled Coming soon tooltip
        login_html = client.get("/login/").content.decode("utf-8")
        assert 'title="Coming soon"' in login_html

    def test_plan_job_limit_enforced_and_match_score_and_status_history(
        self, client, auth_client, employer_user, company, seeker_user, category, skill_python, skill_django, valid_pdf_file
    ):
        # Free plan default limit = 3
        company.plan_name = "Free"
        company.job_limit = 3
        company.is_verified = True
        company.save()

        client.force_login(employer_user)
        future_date = (timezone.localdate() + timedelta(days=20)).isoformat()
        for idx in range(3):
            r = client.post(
                "/employer/post-job/",
                {
                    "title": f"Backend Developer {idx + 1}",
                    "category": category.id,
                    "job_type": "full-time",
                    "work_mode": "on-site",
                    "openings": "1",
                    "location": "Bengaluru",
                    "experience_min": "1",
                    "experience_max": "5",
                    "salary_min": "10",
                    "salary_max": "25",
                    "currency": "INR",
                    "education_requirement": "Bachelor's Degree",
                    "description": "Build scalable REST APIs and microservices with Python, Django, and MySQL.",
                    "skills_input": "Python, Django",
                    "expires_date": future_date,
                    "submit_action": "publish",
                },
            )
            assert r.status_code == 302

        # 4th job blocked
        blocked = client.post(
            "/employer/post-job/",
            {
                "title": "Fourth Exceeded Job",
                "category": category.id,
                "job_type": "full-time",
                "work_mode": "on-site",
                "openings": "1",
                "location": "Bengaluru",
                "experience_min": "1",
                "experience_max": "5",
                "salary_min": "10",
                "salary_max": "25",
                "currency": "INR",
                "description": "This fourth job exceeds the Free plan limit of three job postings.",
                "skills_input": "Python",
                "expires_date": future_date,
                "submit_action": "publish",
            },
        )
        assert blocked.status_code == 200
        assert "Plan limit reached" in blocked.content.decode("utf-8")
        assert Job.objects.filter(company=company).count() == 3

        # Apply with NO skills -> match_score is None -> "-" rendered
        first_job = Job.objects.filter(company=company).order_by("id").first()
        api_apply_no_skills = auth_client.post(
            f"/api/v1/jobs/{first_job.id}/apply/",
            {"cover_note": "No skills yet", "resume_file": valid_pdf_file},
            format="multipart",
        )
        assert api_apply_no_skills.status_code == 201
        app1 = Application.objects.get(job=first_job, applicant=seeker_user)
        assert app1.match_score is None

        # Add skills + education to seeker, apply to second job -> weighted match_score computed
        sp = JobSeekerProfile.objects.get(user=seeker_user)
        sp.skills.add(skill_python, skill_django)
        sp.expected_salary_lpa = 18
        sp.save()
        Education.objects.create(
            profile=sp, degree="B.Tech", institution="NIT", start_year=2017, end_year=2021
        )
        second_job = Job.objects.filter(company=company).order_by("id")[1]
        api_apply_with_skills = auth_client.post(
            f"/api/v1/jobs/{second_job.id}/apply/",
            {"cover_note": "Full match candidate"},
            format="json",
        )
        assert api_apply_with_skills.status_code == 201
        app2 = Application.objects.get(job=second_job, applicant=seeker_user)
        assert app2.match_score == 100

        # Employer views dashboard -> JSON scripts contain real counts, "-" for app1, "100%" for app2
        client.force_login(employer_user)
        dash_resp = client.get("/employer/dashboard/")
        dash_html = dash_resp.content.decode("utf-8")
        assert "100%" in dash_html
        assert ">-<" in dash_html

        # Parse json_script bar chart payload
        bar_match = re.search(r'<script id="emp-bar-data" type="application/json">(.*?)</script>', dash_html)
        assert bar_match is not None
        bar_json = json.loads(bar_match.group(1))
        assert sum(bar_json["counts"]) == 2

        # Employer updates status on applicant details -> creates history + candidate notification
        upd = client.post(
            f"/employer/applicants/{app2.id}/",
            {"action": "status", "status": "shortlisted", "note": "Great profile!"},
            follow=True,
        )
        assert upd.status_code == 200
        app2.refresh_from_db()
        assert app2.status == ApplicationStatus.SHORTLISTED
        assert app2.viewed_at is not None
        assert ApplicationStatusHistory.objects.filter(
            application=app2, to_status=ApplicationStatus.SHORTLISTED
        ).exists()
        assert Notification.objects.filter(recipient=seeker_user).exists()

    def test_backfill_employer_profiles_management_command(self):
        legacy_emp = User.objects.create_user(
            email="legacy@oldcorp.com",
            password="Strong@Password9",
            full_name="Legacy Recruiter",
            mobile="9899887766",
            role=UserRole.EMPLOYER,
            _skip_employer_signal=True,
        )
        assert not EmployerProfile.objects.filter(user=legacy_emp).exists()

        call_command("backfill_employer_profiles")
        legacy_emp.refresh_from_db()
        assert EmployerProfile.objects.filter(user=legacy_emp).exists()
        assert legacy_emp.employer_profile.company is not None
