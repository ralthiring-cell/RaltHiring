"""URL routing for /api/v1/assessments/* endpoints."""

from django.urls import path

from profiles import assessment_views as views

app_name = "assessments"

urlpatterns = [
    path("", views.AssessmentListView.as_view(), name="list"),
    path("my-badges/", views.MyBadgesView.as_view(), name="my-badges"),
    path("attempts/", views.MyAttemptsView.as_view(), name="attempts"),
    path("attempts/<int:attempt_id>/submit/", views.AssessmentSubmitView.as_view(), name="attempt-submit"),
    path("<slug:slug>/start/", views.AssessmentStartView.as_view(), name="start"),
]
