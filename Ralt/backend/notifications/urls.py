"""URL routing for /api/v1/notifications/* endpoints."""

from django.urls import path

from notifications import email_views, views

app_name = "notifications"

urlpatterns = [
    path("", views.NotificationListView.as_view(), name="list"),
    path("unread-count/", views.UnreadNotificationCountView.as_view(), name="unread-count"),
    path("read-all/", views.NotificationMarkAllReadView.as_view(), name="read-all"),
    path("preferences/", email_views.EmailPreferenceView.as_view(), name="preferences"),
    path("unsubscribe/", email_views.UnsubscribeView.as_view(), name="unsubscribe"),
    path("webhooks/email/", email_views.EmailBounceWebhookView.as_view(), name="webhook-email"),
    path("<int:notification_id>/read/", views.NotificationMarkReadView.as_view(), name="mark-read"),
]
