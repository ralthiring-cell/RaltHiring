"""URL routing for /api/v1/masters/* and /api/v1/articles/* endpoints."""

from django.urls import path

from core import views

masters_urlpatterns = [
    path("", views.CombinedMastersView.as_view(), name="masters-combined"),
    path("industries/", views.IndustryListView.as_view(), name="masters-industries"),
    path("departments/", views.DepartmentListView.as_view(), name="masters-departments"),
    path("skills/", views.SkillListView.as_view(), name="masters-skills"),
    path("locations/", views.LocationListView.as_view(), name="masters-locations"),
    path("education-levels/", views.EducationLevelListView.as_view(), name="masters-education"),
]

articles_urlpatterns = [
    path("", views.ArticleListView.as_view(), name="articles-list"),
    path("<slug:slug>/", views.ArticleDetailView.as_view(), name="articles-detail"),
]
