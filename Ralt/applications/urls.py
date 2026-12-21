"""Applications URL routing."""
from django.urls import path

from .views import (
    ApplicationDetailView,
    ApplicationResumeDownloadView,
    ApplicationStatusUpdateView,
    ApplyJobView,
    MyApplicationsListView,
    WithdrawApplicationView,
)

urlpatterns = [
    path("", ApplyJobView.as_view(), name="application-create"),
    path("apply/", ApplyJobView.as_view(), name="application-apply"),
    path("my/", MyApplicationsListView.as_view(), name="application-my-list"),
    path("<int:pk>/", ApplicationDetailView.as_view(), name="application-detail"),
    path("<int:pk>/withdraw/", WithdrawApplicationView.as_view(), name="application-withdraw"),
    path("<int:pk>/status/", ApplicationStatusUpdateView.as_view(), name="application-status"),
    path(
        "<int:pk>/resume/download/",
        ApplicationResumeDownloadView.as_view(),
        name="application-resume-download",
    ),
]
