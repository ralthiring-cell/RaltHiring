from django.urls import path
from . import views
urlpatterns = [
 path("", views.job_board, name="job_board"), path("jobs/search/", views.job_search, name="job_search"),
 path("jobs/<slug:slug>/", views.job_detail, name="job_detail"),
 path("dashboard/", views.dashboard, name="dashboard"),
 path("employer/", views.employer_dashboard, name="employer_dashboard"),
 path("candidate/", views.candidate_dashboard, name="candidate_dashboard"),
 path("referrer/", views.referrer_dashboard, name="referrer_dashboard"),
 path("moderation/", views.compliance_moderation, name="compliance_moderation"),
 path("applications/<int:pk>/", views.application_detail, name="application_detail"),
 path("api/applications/<int:pk>/transition/", views.transition_application, name="transition_application"),
 path("api/applications/<int:pk>/offer/", views.candidate_offer_response, name="candidate_offer_response"),
 path("api/applications/<int:pk>/verify/", views.verify_application, name="verify_application"),
 path("api/applications/<int:pk>/onboarding/", views.onboarding_task, name="onboarding_task"),
 path("api/requisitions/<int:pk>/decision/", views.requisition_decision, name="requisition_decision"),
 path("api/jobs/<int:pk>/publish/", views.publish_job, name="publish_job"),
 path("api/referrals/create/", views.create_referral, name="create_referral"),
 path("api/fraud/<int:pk>/", views.moderation_action, name="moderation_action"),
 path("accounts/login/", views.login_view, name="login"), path("accounts/logout/", views.logout_view, name="logout"),
]
