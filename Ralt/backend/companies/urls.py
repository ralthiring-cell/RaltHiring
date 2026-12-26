"""URL routing for /api/v1/companies/* endpoints."""

from django.urls import path

from companies import views

app_name = "companies"

urlpatterns = [
    path("", views.CompanyListView.as_view(), name="list"),
    path("<slug:slug>/", views.CompanyDetailView.as_view(), name="detail"),
    path("<slug:slug>/reviews/", views.CompanyReviewsView.as_view(), name="reviews"),
]
