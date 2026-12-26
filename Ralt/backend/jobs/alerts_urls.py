"""URL routing for /api/v1/alerts/* endpoints."""

from django.urls import path

from jobs import alerts_views

app_name = "alerts"

urlpatterns = [
    path("", alerts_views.JobAlertListCreateView.as_view(), name="list-create"),
    path("<int:alert_id>/", alerts_views.JobAlertDetailView.as_view(), name="detail"),
]
