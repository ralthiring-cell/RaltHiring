"""URL routing for /api/v1/privacy/* (DPDP Act 2023)."""

from django.urls import path

from core import privacy_views as views

app_name = "privacy"

urlpatterns = [
    path("consents/", views.ConsentCreateView.as_view(), name="consents"),
    path("exports/", views.DataExportView.as_view(), name="exports"),
    path("exports/<int:export_id>/download/", views.DataExportDownloadView.as_view(), name="export-download"),
    path("deletion/", views.AccountDeletionView.as_view(), name="deletion"),
]
