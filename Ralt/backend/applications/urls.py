"""URL routing for /api/v1/applications/* endpoints."""

from django.urls import path

from applications import interview_views, views

app_name = "applications"

urlpatterns = [
    path("", views.ApplicationListCreateView.as_view(), name="list-create"),
    path("interviews/", interview_views.CandidateInterviewListView.as_view(), name="interviews-list"),
    path(
        "interviews/<int:interview_id>/respond/",
        interview_views.CandidateInterviewRespondView.as_view(),
        name="interviews-respond",
    ),
    path(
        "interviews/<int:interview_id>/ics/",
        interview_views.CandidateInterviewICSView.as_view(),
        name="interviews-ics",
    ),
    path("<int:application_id>/", views.ApplicationDetailView.as_view(), name="detail"),
    path("<int:application_id>/withdraw/", views.ApplicationWithdrawView.as_view(), name="withdraw"),
]
