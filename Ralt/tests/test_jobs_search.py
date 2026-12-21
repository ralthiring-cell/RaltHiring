"""Job CRUD, search filtering, autocomplete, categories, and saved jobs tests."""
from datetime import timedelta

from django.utils import timezone
import pytest
from rest_framework import status

from core.choices import JobStatus, JobType, WorkMode
from jobs.models import Job, JobCategory, JobSkill, Skill


@pytest.mark.django_db
class TestJobSearchAndFilters:
    def test_public_list_excludes_closed_and_expired_jobs(
        self, api_client, active_job, closed_job, expired_job
    ):
        resp = api_client.get("/api/v1/jobs/")
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data["success"] is True
        ids = [item["id"] for item in resp.data["data"]["results"]]
        assert active_job.id in ids
        assert closed_job.id not in ids
        assert expired_job.id not in ids

    def test_search_filters_and_sorting(
        self, api_client, company, second_company, employer_user, category, skill_python
    ):
        marketing_cat = JobCategory.objects.create(name="Marketing", slug="marketing")
        seo_skill = Skill.objects.create(name="SEO", slug="seo")

        j1 = Job.objects.create(
            title="Lead Python Architect",
            slug="lead-python-architect",
            description="Architect high-throughput distributed Python services.",
            company=company,
            posted_by=employer_user,
            category=category,
            location="Bengaluru",
            job_type=JobType.FULL_TIME,
            work_mode=WorkMode.HYBRID,
            experience_min=5,
            experience_max=9,
            salary_min=32,
            salary_max=48,
            openings=2,
            status=JobStatus.ACTIVE,
            is_featured=True,
            is_approved=True,
            posted_at=timezone.now() - timedelta(hours=4),
            expires_at=timezone.now() + timedelta(days=30),
        )
        JobSkill.objects.create(job=j1, skill=skill_python)

        j2 = Job.objects.create(
            title="Growth Marketing Intern",
            slug="growth-marketing-intern",
            description="Learn SEO and digital acquisition campaigns.",
            company=second_company,
            posted_by=employer_user,
            category=marketing_cat,
            location="Remote",
            job_type=JobType.INTERNSHIP,
            work_mode=WorkMode.REMOTE,
            experience_min=0,
            experience_max=1,
            salary_min=2,
            salary_max=4,
            openings=5,
            status=JobStatus.ACTIVE,
            is_featured=False,
            is_approved=True,
            posted_at=timezone.now() - timedelta(days=10),
            expires_at=timezone.now() + timedelta(days=30),
        )
        JobSkill.objects.create(job=j2, skill=seo_skill)

        # Keyword search matching skill or title
        r_kw = api_client.get("/api/v1/jobs/?q=Python")
        assert r_kw.status_code == status.HTTP_200_OK
        assert [j["id"] for j in r_kw.data["data"]["results"]] == [j1.id]

        # Experience dropdown filter ("Fresher" vs "5+ Years")
        r_fresh = api_client.get("/api/v1/jobs/?exp=Fresher")
        assert [j["id"] for j in r_fresh.data["data"]["results"]] == [j2.id]

        r_5plus = api_client.get("/api/v1/jobs/?exp=5%2B+Years")
        assert [j["id"] for j in r_5plus.data["data"]["results"]] == [j1.id]

        # Salary range filter ("30+")
        r_sal = api_client.get("/api/v1/jobs/?sal=30%2B")
        assert [j["id"] for j in r_sal.data["data"]["results"]] == [j1.id]

        # Posted within 24h vs 7d
        r_24h = api_client.get("/api/v1/jobs/?posted_within=24h")
        ids_24h = [j["id"] for j in r_24h.data["data"]["results"]]
        assert j1.id in ids_24h
        assert j2.id not in ids_24h

        # Job type + category + sort by salary
        r_type = api_client.get("/api/v1/jobs/?job_type=internship&category=marketing")
        assert [j["id"] for j in r_type.data["data"]["results"]] == [j2.id]

        r_sort = api_client.get("/api/v1/jobs/?sort=salary")
        assert r_sort.data["data"]["results"][0]["id"] == j1.id

    def test_popular_searches_suggestions_featured_similar_and_categories(
        self, api_client, active_job
    ):
        # Perform search to populate SearchHistory
        api_client.get("/api/v1/jobs/?q=Python&loc=Bengaluru")

        pop = api_client.get("/api/v1/jobs/popular-searches/")
        assert pop.status_code == status.HTTP_200_OK
        assert any(item["keyword"] == "Python" for item in pop.data["data"])

        sug = api_client.get("/api/v1/jobs/suggestions/?q=Py")
        assert sug.status_code == status.HTTP_200_OK
        assert "Python" in sug.data["data"]["skills"]
        assert "Senior Python Backend Engineer" in sug.data["data"]["titles"]

        feat = api_client.get("/api/v1/jobs/featured/")
        assert feat.status_code == status.HTTP_200_OK
        assert len(feat.data["data"]) >= 1

        cats = api_client.get("/api/v1/categories/")
        assert cats.status_code == status.HTTP_200_OK
        assert cats.data["data"][0]["active_jobs_count"] == 1

        # Detail view increments views_count
        before = active_job.views_count
        det = api_client.get(f"/api/v1/jobs/{active_job.id}/")
        assert det.status_code == status.HTTP_200_OK
        assert det.data["data"]["views_count"] == before + 1

        sim = api_client.get(f"/api/v1/jobs/{active_job.id}/similar/")
        assert sim.status_code == status.HTTP_200_OK

    def test_saved_jobs_and_close_job(self, auth_client, employer_client, active_job):
        save_resp = auth_client.post(f"/api/v1/saved-jobs/{active_job.id}/")
        assert save_resp.status_code == status.HTTP_201_CREATED

        list_resp = auth_client.get("/api/v1/saved-jobs/")
        assert list_resp.data["data"]["pagination"]["count"] == 1

        toggle_resp = auth_client.post(f"/api/v1/jobs/{active_job.id}/toggle-save/")
        assert toggle_resp.status_code == status.HTTP_200_OK
        assert toggle_resp.data["data"]["is_saved"] is False

        close_resp = employer_client.post(f"/api/v1/jobs/{active_job.id}/close/")
        assert close_resp.status_code == status.HTTP_200_OK
        assert close_resp.data["data"]["status"] == JobStatus.CLOSED
