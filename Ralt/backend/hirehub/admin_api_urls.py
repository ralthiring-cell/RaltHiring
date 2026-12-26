"""Unified URL routing for /api/v1/admin/* (Recruiter / Moderator / Super Admin APIs)."""

from django.urls import path

from accounts import admin_views as account_admin
from analytics import views as analytics_views
from applications import admin_views as app_admin
from applications import interview_views as intv_admin
from companies import admin_views as company_admin
from core import admin_views as core_admin
from jobs import admin_views as job_admin
from moderation import admin_views as mod_admin

app_name = "admin_api"

urlpatterns = [
    # Dashboard & reports
    path("dashboard/", analytics_views.AdminDashboardView.as_view(), name="dashboard"),
    path("reports/", analytics_views.AdminReportsView.as_view(), name="reports"),
    # Jobs CRUD + duplicate + bulk ops
    path("jobs/", job_admin.AdminJobListCreateView.as_view(), name="jobs-list-create"),
    path("jobs/bulk/", job_admin.AdminJobBulkView.as_view(), name="jobs-bulk"),
    path("jobs/<int:job_id>/", job_admin.AdminJobDetailView.as_view(), name="jobs-detail"),
    path("jobs/<int:job_id>/duplicate/", job_admin.AdminJobDuplicateView.as_view(), name="jobs-duplicate"),
    # Applications ATS / Kanban / Notes / Export
    path("applications/", app_admin.AdminApplicationListView.as_view(), name="apps-list"),
    path("applications/bulk-status/", app_admin.AdminApplicationBulkStatusView.as_view(), name="apps-bulk-status"),
    path("applications/export/", app_admin.AdminApplicationExportView.as_view(), name="apps-export"),
    path("applications/<int:application_id>/", app_admin.AdminApplicationDetailView.as_view(), name="apps-detail"),
    path("applications/<int:application_id>/status/", app_admin.AdminApplicationStatusView.as_view(), name="apps-status"),
    path("applications/<int:application_id>/notes/", app_admin.AdminApplicationNoteView.as_view(), name="apps-notes"),
    path(
        "applications/<int:application_id>/interviews/",
        intv_admin.AdminApplicationScheduleInterviewView.as_view(),
        name="apps-schedule-interview",
    ),
    # Interviews scheduler
    path("interviews/", intv_admin.AdminInterviewListView.as_view(), name="interviews-list"),
    path("interviews/<int:interview_id>/", intv_admin.AdminInterviewDetailView.as_view(), name="interviews-detail"),
    path("interviews/<int:interview_id>/ics/", intv_admin.AdminInterviewICSView.as_view(), name="interviews-ics"),
    # Companies & review moderation
    path("companies/", company_admin.AdminCompanyListCreateView.as_view(), name="companies-list-create"),
    path("companies/<int:company_id>/", company_admin.AdminCompanyDetailView.as_view(), name="companies-detail"),
    path("reviews/", company_admin.AdminReviewListView.as_view(), name="reviews-list"),
    path("reviews/<int:review_id>/moderate/", company_admin.AdminReviewModerateView.as_view(), name="reviews-moderate"),
    # Users
    path("users/", account_admin.AdminUserListView.as_view(), name="users-list"),
    path("users/<int:user_id>/block/", account_admin.AdminUserBlockView.as_view(), name="users-block"),
    # Masters CRUD
    path("masters/<str:resource>/", core_admin.AdminMasterListCreateView.as_view(), name="masters-list-create"),
    path("masters/<str:resource>/<int:item_id>/", core_admin.AdminMasterDetailView.as_view(), name="masters-detail"),
    # Articles CRUD
    path("articles/", core_admin.AdminArticleListCreateView.as_view(), name="articles-list-create"),
    path("articles/<int:article_id>/", core_admin.AdminArticleDetailView.as_view(), name="articles-detail"),
    # Immutable audit log & site settings
    path("audit-logs/", core_admin.AdminAuditLogListView.as_view(), name="audit-logs"),
    path("settings/", core_admin.AdminSiteSettingsView.as_view(), name="site-settings"),
    # Phase 2 Trust & Safety
    path("moderation/jobs/", mod_admin.AdminModerationQueueView.as_view(), name="mod-jobs-queue"),
    path("moderation/jobs/bulk/", mod_admin.AdminModerationBulkView.as_view(), name="mod-jobs-bulk"),
    path("moderation/jobs/<int:job_id>/decide/", mod_admin.AdminModerationDecideView.as_view(), name="mod-jobs-decide"),
    path("reports/", mod_admin.AdminReportsQueueView.as_view(), name="reports-queue"),
    path("reports/<int:report_id>/handle/", mod_admin.AdminReportHandleView.as_view(), name="reports-handle"),
    path("appeals/<int:appeal_id>/review/", mod_admin.AdminAppealReviewView.as_view(), name="appeals-review"),
    path("blocklist/", mod_admin.AdminBlocklistView.as_view(), name="blocklist"),
    path("kyc/", mod_admin.AdminKYCListCreateView.as_view(), name="kyc-list-create"),
    path("kyc/domain-confirm/", mod_admin.AdminKYCDomainConfirmView.as_view(), name="kyc-domain-confirm"),
    path("kyc/<int:kyc_id>/review/", mod_admin.AdminKYCReviewView.as_view(), name="kyc-review"),
]
