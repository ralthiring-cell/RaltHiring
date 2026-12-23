"""Companies public URL routing."""
from django.urls import path

from .views import (
    CompanyDetailView,
    CompanyJobsListView,
    CompanyListView,
    CompanyReviewListCreateView,
)

urlpatterns = [
    path("", CompanyListView.as_view(), name="company-list"),
    path("<str:identifier>/", CompanyDetailView.as_view(), name="company-detail"),
    path("<str:identifier>/jobs/", CompanyJobsListView.as_view(), name="company-jobs"),
    path("<str:identifier>/reviews/", CompanyReviewListCreateView.as_view(), name="company-reviews"),
]
