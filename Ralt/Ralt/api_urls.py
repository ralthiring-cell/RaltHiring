"""Versioned v1 REST API URL configuration."""
from django.urls import include, path

from accounts.views import (
    AdminPlatformStatsView,
    AdminUserDetailView,
    AdminUserListView,
    PublicPlatformStatsView,
)
from applications.views import EmployerApplicantsListView
from companies.views import (
    AdminCompanyApproveView,
    AdminCompanyBanView,
    AdminCompanyListView,
    EmployerCompanyProfileView,
    EmployerDashboardView,
)
from jobs.views import (
    AdminJobListView,
    AdminJobModerateView,
    CategoryListView,
    EmployerJobsListView,
    JobAlertDetailView,
    JobAlertListCreateView,
    SavedJobActionView,
    SavedJobListView,
    SkillListView,
)

urlpatterns = [
    path("auth/", include("accounts.urls")),
    path("profiles/", include("profiles.urls")),
    path("companies/", include("companies.urls")),
    path("jobs/", include("jobs.urls")),
    path("applications/", include("applications.urls")),
    path("notifications/", include("notifications.urls")),
    path("categories/", CategoryListView.as_view(), name="category-list"),
    path("skills/", SkillListView.as_view(), name="skill-list"),
    path("saved-jobs/", SavedJobListView.as_view(), name="saved-job-list"),
    path("saved-jobs/<int:job_id>/", SavedJobActionView.as_view(), name="saved-job-action"),
    path("job-alerts/", JobAlertListCreateView.as_view(), name="job-alert-list-create"),
    path("job-alerts/<int:pk>/", JobAlertDetailView.as_view(), name="job-alert-detail"),
    path("stats/platform/", PublicPlatformStatsView.as_view(), name="platform-stats"),
    # Employer portal APIs
    path("employer/dashboard/", EmployerDashboardView.as_view(), name="employer-dashboard"),
    path("employer/company/", EmployerCompanyProfileView.as_view(), name="employer-company"),
    path("employer/jobs/", EmployerJobsListView.as_view(), name="employer-jobs"),
    path(
        "employer/jobs/<int:job_id>/applicants/",
        EmployerApplicantsListView.as_view(),
        name="employer-job-applicants",
    ),
    path(
        "employer/applicants/",
        EmployerApplicantsListView.as_view(),
        name="employer-applicants",
    ),
    # Admin moderation & analytics APIs
    path("admin/stats/", AdminPlatformStatsView.as_view(), name="admin-stats"),
    path("admin/users/", AdminUserListView.as_view(), name="admin-user-list"),
    path("admin/users/<int:pk>/", AdminUserDetailView.as_view(), name="admin-user-detail"),
    path("admin/companies/", AdminCompanyListView.as_view(), name="admin-company-list"),
    path(
        "admin/companies/<int:pk>/approve/",
        AdminCompanyApproveView.as_view(),
        name="admin-company-approve",
    ),
    path(
        "admin/companies/<int:pk>/ban/",
        AdminCompanyBanView.as_view(),
        name="admin-company-ban",
    ),
    path("admin/jobs/", AdminJobListView.as_view(), name="admin-job-list"),
    path("admin/jobs/<int:pk>/moderate/", AdminJobModerateView.as_view(), name="admin-job-moderate"),
]
