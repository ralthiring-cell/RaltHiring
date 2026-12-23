"""URL routing for /api/v1/applications/* endpoints."""

from django.urls import path

from applications import views

app_name = "applications"

urlpatterns = [
    path("", views.ApplicationListCreateView.as_view(), name="list-create"),
    path("<int:application_id>/", views.ApplicationDetailView.as_view(), name="detail"),
    path("<int:application_id>/withdraw/", views.ApplicationWithdrawView.as_view(), name="withdraw"),
]
