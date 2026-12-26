"""Root URL configuration for RALT Hiring."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from core.metrics import PrometheusMetricsView
from core.seo_views import (
    JobSeoStatusView,
    RobotsTxtView,
    SitemapArticlesView,
    SitemapCompaniesView,
    SitemapIndexView,
    SitemapJobsChunkView,
    SitemapStaticView,
)

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("metrics", PrometheusMetricsView.as_view(), name="prometheus-metrics"),
    path("robots.txt", RobotsTxtView.as_view(), name="robots-txt"),
    path("sitemap.xml", SitemapIndexView.as_view(), name="sitemap-index"),
    path("sitemap-static.xml", SitemapStaticView.as_view(), name="sitemap-static"),
    path("sitemap-companies.xml", SitemapCompaniesView.as_view(), name="sitemap-companies"),
    path("sitemap-articles.xml", SitemapArticlesView.as_view(), name="sitemap-articles"),
    path("sitemap-jobs-<int:page>.xml", SitemapJobsChunkView.as_view(), name="sitemap-jobs"),
    path("api/v1/seo/jobs/<slug:slug>/", JobSeoStatusView.as_view(), name="seo-job-status"),
    path("api/v1/", include("hirehub.api_urls")),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/redoc/", SpectacularRedocView.as_view(url_name="schema"), name="redoc"),
]
