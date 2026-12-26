"""SEO endpoints: chunked sitemap.xml index, jobs/companies/articles sitemaps, robots.txt, and 410 check."""

from __future__ import annotations

import math
from xml.sax.saxutils import escape

from django.conf import settings
from django.db.models import Q
from django.http import HttpResponse
from django.utils import timezone
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from companies.models import Company
from core.features import is_feature_enabled
from core.models import Article
from core.responses import api_error, api_response
from jobs.models import Job

SITEMAP_CHUNK_SIZE = 1000


def _xml_url_entry(loc: str, lastmod: str = "", changefreq: str = "daily", priority: str = "0.7") -> str:
    parts = [f"<url><loc>{escape(loc)}</loc>"]
    if lastmod:
        parts.append(f"<lastmod>{escape(lastmod)}</lastmod>")
    parts.append(f"<changefreq>{changefreq}</changefreq><priority>{priority}</priority></url>")
    return "".join(parts)


class RobotsTxtView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request: Request) -> HttpResponse:
        base = settings.FRONTEND_URL.rstrip("/")
        lines = [
            "User-agent: *",
            "Allow: /user/",
            "Disallow: /admin/",
            "Disallow: /api/",
            "Disallow: /private_media/",
            f"Sitemap: {base}/sitemap.xml",
            "",
        ]
        return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


class SitemapIndexView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request: Request) -> HttpResponse:
        if not is_feature_enabled("SEO"):
            return HttpResponse("sitemap disabled\n", status=404, content_type="text/plain")
        base = settings.FRONTEND_URL.rstrip("/")
        now = timezone.now()
        job_count = (
            Job.objects.filter(status=Job.Status.PUBLISHED)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
            .count()
        )
        job_chunks = max(1, math.ceil(job_count / SITEMAP_CHUNK_SIZE))
        sitemaps = [f"{base}/sitemap-static.xml", f"{base}/sitemap-companies.xml", f"{base}/sitemap-articles.xml"]
        for page in range(1, job_chunks + 1):
            sitemaps.append(f"{base}/sitemap-jobs-{page}.xml")

        body = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
        ]
        for url in sitemaps:
            body.append(f"<sitemap><loc>{escape(url)}</loc></sitemap>")
        body.append("</sitemapindex>")
        return HttpResponse("\n".join(body), content_type="application/xml; charset=utf-8")


class SitemapStaticView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request: Request) -> HttpResponse:
        base = settings.FRONTEND_URL.rstrip("/")
        pages = [
            f"{base}/user/index.html",
            f"{base}/user/jobs.html",
            f"{base}/user/companies.html",
            f"{base}/user/assessments.html",
            f"{base}/user/career-advice.html",
            f"{base}/user/privacy-policy.html",
            f"{base}/user/terms.html",
        ]
        body = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
            *[_xml_url_entry(p, priority="0.8") for p in pages],
            "</urlset>",
        ]
        return HttpResponse("\n".join(body), content_type="application/xml; charset=utf-8")


class SitemapJobsChunkView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request: Request, page: int) -> HttpResponse:
        base = settings.FRONTEND_URL.rstrip("/")
        now = timezone.now()
        offset = max(0, (page - 1) * SITEMAP_CHUNK_SIZE)
        jobs = (
            Job.objects.filter(status=Job.Status.PUBLISHED)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
            .order_by("-published_at")
            .values("slug", "updated_at")[offset : offset + SITEMAP_CHUNK_SIZE]
        )
        body = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
            *[
                _xml_url_entry(
                    f"{base}/user/job-detail.html?slug={j['slug']}",
                    lastmod=j["updated_at"].date().isoformat() if j["updated_at"] else "",
                    priority="0.9",
                )
                for j in jobs
            ],
            "</urlset>",
        ]
        return HttpResponse("\n".join(body), content_type="application/xml; charset=utf-8")


class SitemapCompaniesView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request: Request) -> HttpResponse:
        base = settings.FRONTEND_URL.rstrip("/")
        rows = Company.objects.all().order_by("slug").values("slug", "updated_at")[:5000]
        body = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
            *[
                _xml_url_entry(
                    f"{base}/user/company-detail.html?slug={c['slug']}",
                    lastmod=c["updated_at"].date().isoformat() if c["updated_at"] else "",
                    changefreq="weekly",
                    priority="0.7",
                )
                for c in rows
            ],
            "</urlset>",
        ]
        return HttpResponse("\n".join(body), content_type="application/xml; charset=utf-8")


class SitemapArticlesView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = []

    def get(self, request: Request) -> HttpResponse:
        base = settings.FRONTEND_URL.rstrip("/")
        rows = (
            Article.objects.filter(status=Article.Status.PUBLISHED)
            .order_by("-published_at")
            .values("slug", "updated_at")[:2000]
        )
        body = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
            *[
                _xml_url_entry(
                    f"{base}/user/career-advice.html?slug={a['slug']}",
                    lastmod=a["updated_at"].date().isoformat() if a["updated_at"] else "",
                    changefreq="monthly",
                    priority="0.6",
                )
                for a in rows
            ],
            "</urlset>",
        ]
        return HttpResponse("\n".join(body), content_type="application/xml; charset=utf-8")


class JobSeoStatusView(APIView):
    """Return 200 for live jobs and HTTP 410 Gone for expired/closed jobs (SEO-friendly)."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request: Request, slug: str) -> Response:
        job = Job.all_objects.filter(slug=slug).first()
        if job is None:
            return api_error("NOT_FOUND", "Job not found.", status=404)
        now = timezone.now()
        is_expired = (
            job.is_deleted
            or job.status != Job.Status.PUBLISHED
            or (job.expires_at is not None and job.expires_at <= now)
        )
        if is_expired:
            return api_error(
                "JOB_EXPIRED",
                "This job listing has expired or closed.",
                details=[{"field": "redirect_url", "message": "/user/jobs.html"}],
                status=410,
            )
        return api_response(
            {
                "slug": job.slug,
                "status": "live",
                "valid_through": job.expires_at.isoformat() if job.expires_at else None,
                "canonical_url": f"{settings.FRONTEND_URL.rstrip('/')}/user/job-detail.html?slug={job.slug}",
            }
        )
