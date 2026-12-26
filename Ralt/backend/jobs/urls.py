"""URL routing for /api/v1/jobs/* endpoints."""

from django.urls import path

from jobs import views

app_name = "jobs"

urlpatterns = [
    path("", views.JobListView.as_view(), name="list"),
    path("facets/", views.JobFacetsView.as_view(), name="facets"),
    path("popular-searches/", views.PopularSearchesView.as_view(), name="popular-searches"),
    path("saved/", views.SavedJobsListView.as_view(), name="saved"),
    path("<slug:slug>/", views.JobDetailView.as_view(), name="detail"),
    path("<slug:slug>/similar/", views.SimilarJobsView.as_view(), name="similar"),
    path("<slug:slug>/save/", views.JobSaveToggleView.as_view(), name="save"),
]
