"""URL routing for /api/v1/profiles/* endpoints."""

from django.urls import path

from profiles import views

app_name = "profiles"

urlpatterns = [
    path("me/", views.MyProfileView.as_view(), name="me"),
    path("me/photo/", views.MyProfilePhotoView.as_view(), name="photo"),
    path("me/resumes/", views.MyResumesView.as_view(), name="resumes"),
    path("me/resumes/<int:resume_id>/", views.MyResumeDetailView.as_view(), name="resume-detail"),
    path(
        "me/resumes/<int:resume_id>/set-default/",
        views.MyResumeSetDefaultView.as_view(),
        name="resume-default",
    ),
    path(
        "me/resumes/<int:resume_id>/download-url/",
        views.MyResumeDownloadUrlView.as_view(),
        name="resume-download-url",
    ),
    path("resumes/download/", views.PrivateResumeDownloadView.as_view(), name="resume-download"),
    path("me/skills/", views.MySkillsView.as_view(), name="skills"),
    path("me/skills/<int:entry_id>/", views.MySkillDetailView.as_view(), name="skill-detail"),
    path("me/education/", views.MyEducationView.as_view(), name="education"),
    path("me/education/<int:entry_id>/", views.MyEducationDetailView.as_view(), name="education-detail"),
    path("me/experience/", views.MyExperienceView.as_view(), name="experience"),
    path("me/experience/<int:entry_id>/", views.MyExperienceDetailView.as_view(), name="experience-detail"),
]
