"""Root URL configuration for RaltHiring (REST APIs + Swagger + Frontend templates)."""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/", include("Ralt.api_urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="api-schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="api-schema"), name="redoc"),
    # Serve existing RaltHiring HTML/CSS/JS frontend on http://127.0.0.1:8000
    path("", include("jobportal.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler400 = "core.error_views.bad_request_view"
handler403 = "core.error_views.permission_denied_view"
handler404 = "core.error_views.page_not_found_view"
handler500 = "core.error_views.server_error_view"
