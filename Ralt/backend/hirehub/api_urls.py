"""Versioned REST API routing (/api/v1/*)."""

from django.urls import include, path

from core.urls import articles_urlpatterns, masters_urlpatterns
from core.views import HealthCheckView, ReadinessCheckView

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health"),
    path("ready/", ReadinessCheckView.as_view(), name="ready"),
    path("auth/", include("accounts.urls", namespace="accounts")),
    path("profiles/", include("profiles.urls", namespace="profiles")),
    path("companies/", include("companies.urls", namespace="companies")),
    path("jobs/", include("jobs.urls", namespace="jobs")),
    path("applications/", include("applications.urls", namespace="applications")),
    path("notifications/", include("notifications.urls", namespace="notifications")),
    path("alerts/", include("jobs.alerts_urls", namespace="alerts")),
    path("assessments/", include("profiles.assessment_urls", namespace="assessments")),
    path("privacy/", include("core.privacy_urls", namespace="privacy")),
    path("moderation/", include("moderation.urls", namespace="moderation")),
    path("masters/", include((masters_urlpatterns, "masters"))),
    path("articles/", include((articles_urlpatterns, "articles"))),
    path("admin/", include("hirehub.admin_api_urls", namespace="admin_api")),
]
