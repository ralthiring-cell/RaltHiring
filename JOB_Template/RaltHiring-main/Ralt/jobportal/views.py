"""CareerBridge page views.

The CareerBridge templates are front-end demos, so these views simply render
the converted templates. Dashboard views also provide the sidebar/topbar
context used by the shared dashboard shells.
"""
from django.shortcuts import render


def home(request):
    return render(request, "public/home.html")


# Kept for compatibility with the original RaltHiring skeleton route.
index = home


def jobs(request):
    return render(request, "public/jobs.html")


def job_details(request):
    return render(request, "public/job_details.html")


def advanced_search(request):
    return render(request, "public/advanced_search.html")


def companies(request):
    return render(request, "public/companies.html")


def company_profile(request):
    return render(request, "public/company_profile.html")


def about(request):
    return render(request, "public/about.html")


def contact(request):
    return render(request, "public/contact.html")


def faq(request):
    return render(request, "public/faq.html")


def pricing(request):
    return render(request, "public/pricing.html")


def login(request):
    return render(request, "auth/login.html")


def register(request):
    return render(request, "auth/register.html")


def register_candidate(request):
    return render(request, "auth/register_candidate.html")


def register_employer(request):
    return render(request, "auth/register_employer.html")


def forgot_password(request):
    return render(request, "auth/forgot_password.html")


def reset_password(request):
    return render(request, "auth/reset_password.html")


def _candidate_page(request, template, active_nav, dash_title, dash_search="Search jobs..."):
    return render(
        request,
        template,
        {
            "active_nav": active_nav,
            "dash_title": dash_title,
            "dash_search": dash_search,
        },
    )


def candidate_dashboard(request):
    return _candidate_page(
        request, "candidate/dashboard.html", "dashboard", "Candidate Dashboard"
    )


def candidate_profile(request):
    return _candidate_page(
        request, "candidate/profile.html", "profile", "My Profile"
    )


def candidate_edit_profile(request):
    return _candidate_page(
        request, "candidate/edit_profile.html", "edit-profile", "Edit Profile"
    )


def candidate_applications(request):
    return _candidate_page(
        request, "candidate/applications.html", "applications", "My Applications"
    )


def candidate_saved_jobs(request):
    return _candidate_page(
        request, "candidate/saved_jobs.html", "saved-jobs", "Saved Jobs"
    )


def candidate_recommended_jobs(request):
    return _candidate_page(
        request,
        "candidate/recommended_jobs.html",
        "recommended-jobs",
        "Recommended Jobs",
    )


def candidate_resume(request):
    return _candidate_page(
        request, "candidate/resume.html", "resume", "Resume Management"
    )


def candidate_notifications(request):
    return _candidate_page(
        request, "candidate/notifications.html", "notifications", "Notifications"
    )


def _employer_page(request, template, active_nav, dash_title, dash_search="Search applicants..."):
    return render(
        request,
        template,
        {
            "active_nav": active_nav,
            "dash_title": dash_title,
            "dash_search": dash_search,
        },
    )


def employer_dashboard(request):
    return _employer_page(
        request, "employer/dashboard.html", "dashboard", "Employer Dashboard"
    )


def employer_company_profile(request):
    return _employer_page(
        request,
        "employer/company_profile.html",
        "company-profile",
        "Company Profile",
    )


def employer_post_job(request):
    return _employer_page(
        request, "employer/post_job.html", "post-job", "Post a New Job"
    )


def employer_manage_jobs(request):
    return _employer_page(
        request,
        "employer/manage_jobs.html",
        "manage-jobs",
        "Manage Posted Jobs",
    )


def employer_applicants(request):
    return _employer_page(
        request, "employer/applicants.html", "applicants", "Applicants"
    )


def employer_applicant_details(request):
    return _employer_page(
        request, "employer/applicant_details.html", "", "Dashboard"
    )


def employer_edit_job(request):
    return _employer_page(request, "employer/edit_job.html", "", "Dashboard")
