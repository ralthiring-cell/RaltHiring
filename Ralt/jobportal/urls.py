from django.urls import path

from . import views

app_name = "ralthiring"

urlpatterns = [
    # Public website
    path("", views.home, name="home"),
    path("index/", views.index, name="index"),
    path("jobs/", views.jobs, name="jobs"),
    path("job-details/", views.job_details, name="job_details"),
    path("advanced-search/", views.advanced_search, name="advanced_search"),
    path("companies/", views.companies, name="companies"),
    path("company-profile/", views.company_profile, name="company_profile"),
    path("about/", views.about, name="about"),
    path("contact/", views.contact, name="contact"),
    path("faq/", views.faq, name="faq"),
    path("pricing/", views.pricing, name="pricing"),
    # Authentication & OAuth
    path("login/", views.login, name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("auth/oauth/google/", views.oauth_google_start, name="oauth_google_start"),
    path("auth/oauth/google/callback/", views.oauth_google_callback, name="oauth_google_callback"),
    path("auth/oauth/linkedin/", views.oauth_linkedin_start, name="oauth_linkedin_start"),
    path("auth/oauth/linkedin/callback/", views.oauth_linkedin_callback, name="oauth_linkedin_callback"),
    path("auth/social/complete/", views.social_complete_signup, name="social_complete"),
    path("register/", views.register, name="register"),
    path("register/candidate/", views.register_candidate, name="register_candidate"),
    path("register/employer/", views.register_employer, name="register_employer"),
    path("forgot-password/", views.forgot_password, name="forgot_password"),
    path("reset-password/", views.reset_password, name="reset_password"),
    # Candidate dashboard & profile
    path("candidate/dashboard/", views.candidate_dashboard, name="candidate_dashboard"),
    path("candidate/profile/", views.candidate_profile, name="candidate_profile"),
    path(
        "candidate/profile/edit/",
        views.candidate_edit_profile,
        name="candidate_edit_profile",
    ),
    path(
        "candidate/profile/education/save/",
        views.candidate_education_save,
        name="candidate_education_save",
    ),
    path(
        "candidate/profile/education/<int:pk>/delete/",
        views.candidate_education_delete,
        name="candidate_education_delete",
    ),
    path(
        "candidate/profile/experience/save/",
        views.candidate_experience_save,
        name="candidate_experience_save",
    ),
    path(
        "candidate/profile/experience/<int:pk>/delete/",
        views.candidate_experience_delete,
        name="candidate_experience_delete",
    ),
    path(
        "candidate/applications/",
        views.candidate_applications,
        name="candidate_applications",
    ),
    path("candidate/saved-jobs/", views.candidate_saved_jobs, name="candidate_saved_jobs"),
    path(
        "candidate/recommended/",
        views.candidate_recommended_jobs,
        name="candidate_recommended_jobs",
    ),
    path("candidate/resume/", views.candidate_resume, name="candidate_resume"),
    path(
        "candidate/resume/download/",
        views.candidate_resume_download,
        name="candidate_resume_download",
    ),
    path(
        "candidate/resume/delete/",
        views.candidate_resume_delete,
        name="candidate_resume_delete",
    ),
    path(
        "candidate/resume/<int:pk>/delete/",
        views.candidate_resume_delete,
        name="candidate_resume_delete_pk",
    ),
    path(
        "candidate/notifications/",
        views.candidate_notifications,
        name="candidate_notifications",
    ),
    # Employer dashboard & portal
    path("employer/dashboard/", views.employer_dashboard, name="employer_dashboard"),
    path(
        "employer/company/",
        views.employer_company_profile,
        name="employer_company_profile",
    ),
    path(
        "employer/company/edit/",
        views.employer_company_edit,
        name="employer_company_edit",
    ),
    path("employer/post-job/", views.employer_post_job, name="employer_post_job"),
    path("employer/manage-jobs/", views.employer_manage_jobs, name="employer_manage_jobs"),
    path("employer/edit-job/", views.employer_edit_job, name="employer_edit_job"),
    path("employer/edit-job/<int:pk>/", views.employer_edit_job, name="employer_edit_job_pk"),
    path("employer/applicants/", views.employer_applicants, name="employer_applicants"),
    path(
        "employer/applicant-details/",
        views.employer_applicant_details,
        name="employer_applicant_details",
    ),
    path(
        "employer/applicants/<int:pk>/",
        views.employer_applicant_details,
        name="employer_applicant_details_pk",
    ),
    path(
        "employer/applicants/<int:pk>/resume/",
        views.employer_applicant_resume_download,
        name="employer_applicant_resume_download",
    ),
]
