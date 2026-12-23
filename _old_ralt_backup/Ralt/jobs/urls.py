"""Jobs URL routing."""
from django.urls import path

from applications.views import ApplyJobView

from .views import (
    FeaturedJobsView,
    JobCloseView,
    JobDetailView,
    JobListCreateView,
    JobToggleSaveView,
    PopularSearchesView,
    SearchSuggestionsView,
    SimilarJobsView,
)

urlpatterns = [
    path("", JobListCreateView.as_view(), name="job-list-create"),
    path("featured/", FeaturedJobsView.as_view(), name="job-featured"),
    path("popular-searches/", PopularSearchesView.as_view(), name="job-popular-searches"),
    path("suggestions/", SearchSuggestionsView.as_view(), name="job-suggestions"),
    path("<str:identifier>/", JobDetailView.as_view(), name="job-detail"),
    path("<str:identifier>/apply/", ApplyJobView.as_view(), name="job-apply"),
    path("<str:identifier>/close/", JobCloseView.as_view(), name="job-close"),
    path("<str:identifier>/similar/", SimilarJobsView.as_view(), name="job-similar"),
    path("<str:identifier>/toggle-save/", JobToggleSaveView.as_view(), name="job-toggle-save"),
]
