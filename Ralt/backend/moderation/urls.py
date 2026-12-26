"""URL routing for /api/v1/moderation/*."""

from django.urls import path

from moderation import views

app_name = "moderation"

urlpatterns = [
    path("reports/", views.FileReportView.as_view(), name="file-report"),
    path("reports/<int:report_id>/appeal/", views.FileAppealView.as_view(), name="file-appeal"),
    path("kyc/download/", views.PrivateKYCDownloadView.as_view(), name="kyc-download"),
]
