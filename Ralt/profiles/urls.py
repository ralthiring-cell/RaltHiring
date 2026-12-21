"""Profiles URL routing."""
from django.urls import path

from .views import (
    EducationDetailView,
    EducationListCreateView,
    ExperienceDetailView,
    ExperienceListCreateView,
    MyProfileView,
    MySkillDeleteView,
    MySkillsView,
    ResumeDeleteView,
    ResumeDownloadView,
    ResumeListUploadView,
    ResumeSetPrimaryView,
)

urlpatterns = [
    path("me/", MyProfileView.as_view(), name="profile-me"),
    path("me/skills/", MySkillsView.as_view(), name="profile-skills"),
    path("me/skills/<int:skill_id>/", MySkillDeleteView.as_view(), name="profile-skill-delete"),
    path("me/education/", EducationListCreateView.as_view(), name="profile-education-list"),
    path("me/education/<int:pk>/", EducationDetailView.as_view(), name="profile-education-detail"),
    path("me/experience/", ExperienceListCreateView.as_view(), name="profile-experience-list"),
    path("me/experience/<int:pk>/", ExperienceDetailView.as_view(), name="profile-experience-detail"),
    path("me/resumes/", ResumeListUploadView.as_view(), name="profile-resume-list"),
    path("me/resumes/<int:pk>/set-primary/", ResumeSetPrimaryView.as_view(), name="profile-resume-primary"),
    path("me/resumes/<int:pk>/download/", ResumeDownloadView.as_view(), name="profile-resume-download"),
    path("me/resumes/<int:pk>/", ResumeDeleteView.as_view(), name="profile-resume-delete"),
]
