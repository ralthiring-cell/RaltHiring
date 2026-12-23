"""Shared pytest fixtures for RaltHiring backend test suite."""
from datetime import timedelta
from io import BytesIO
import zipfile

import pytest
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
import pypdf
from rest_framework.test import APIClient

from accounts.models import User
from accounts.services import issue_jwt_tokens
from companies.models import Company, EmployerProfile
from core.choices import ApprovalStatus, JobStatus, JobType, UserRole, WorkMode
from jobs.models import Job, JobCategory, JobSkill, Skill
from profiles.models import JobSeekerProfile


@pytest.fixture(autouse=True)
def clear_cache_between_tests():
    """Ensure rate-limit cache counters start clean for every test."""
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def seeker_user(db) -> User:
    user = User.objects.create_user(
        email="seeker@example.com",
        password="Strong@Password1",
        first_name="Aarav",
        last_name="Sharma",
        phone="9876543210",
        role=UserRole.JOB_SEEKER,
        is_verified=True,
    )
    profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
    profile.headline = "Backend Python Developer"
    profile.location = "Bengaluru"
    profile.current_city = "Bengaluru"
    profile.total_experience_years = 3.0
    profile.save()
    return user


@pytest.fixture
def second_seeker_user(db) -> User:
    user = User.objects.create_user(
        email="seeker2@example.com",
        password="Strong@Password1",
        first_name="Meera",
        last_name="Iyer",
        phone="9876543219",
        role=UserRole.JOB_SEEKER,
        is_verified=True,
    )
    profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
    profile.location = "Pune"
    profile.current_city = "Pune"
    profile.save()
    return user


@pytest.fixture
def company(db) -> Company:
    return Company.objects.create(
        name="Acme Tech India",
        slug="acme-tech-india",
        industry="IT & Software",
        company_size="500-1,000",
        headquarters="Bengaluru",
        website="https://acmetech.example.com",
        approval_status=ApprovalStatus.APPROVED,
        is_verified=True,
    )


@pytest.fixture
def second_company(db) -> Company:
    return Company.objects.create(
        name="Beta Cloud Systems",
        slug="beta-cloud-systems",
        industry="IT & Software",
        company_size="200-500",
        headquarters="Hyderabad",
        approval_status=ApprovalStatus.APPROVED,
        is_verified=True,
    )


@pytest.fixture
def employer_user(db, company) -> User:
    user = User.objects.create_user(
        email="hr@acmetech.com",
        password="Strong@Password1",
        first_name="Priya",
        last_name="Nair",
        phone="9876543211",
        role=UserRole.EMPLOYER,
        is_verified=True,
        _skip_employer_signal=True,
    )
    EmployerProfile.objects.create(
        user=user,
        company=company,
        designation="Talent Lead",
    )
    return user


@pytest.fixture
def other_employer_user(db, second_company) -> User:
    user = User.objects.create_user(
        email="hr@betacloud.com",
        password="Strong@Password1",
        first_name="Rohan",
        last_name="Verma",
        phone="9876543212",
        role=UserRole.EMPLOYER,
        is_verified=True,
        _skip_employer_signal=True,
    )
    EmployerProfile.objects.create(
        user=user,
        company=second_company,
        designation="HR Manager",
    )
    return user


@pytest.fixture
def admin_user(db) -> User:
    return User.objects.create_superuser(
        email="admin@ralthiring.com",
        password="Admin@Password1",
        first_name="Super",
        last_name="Admin",
        phone="9876543213",
    )


@pytest.fixture
def auth_client(api_client, seeker_user):
    tokens = issue_jwt_tokens(seeker_user)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    return api_client


@pytest.fixture
def employer_client(employer_user):
    client = APIClient()
    tokens = issue_jwt_tokens(employer_user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    return client


@pytest.fixture
def admin_client(admin_user):
    client = APIClient()
    tokens = issue_jwt_tokens(admin_user)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
    return client


@pytest.fixture
def category(db) -> JobCategory:
    return JobCategory.objects.create(
        name="IT & Software",
        slug="it-software",
        icon="bi-code-slash",
    )


@pytest.fixture
def skill_python(db) -> Skill:
    return Skill.objects.create(name="Python", slug="python")


@pytest.fixture
def skill_django(db) -> Skill:
    return Skill.objects.create(name="Django", slug="django")


@pytest.fixture
def active_job(db, company, employer_user, category, skill_python, skill_django) -> Job:
    job = Job.objects.create(
        title="Senior Python Backend Engineer",
        slug="senior-python-backend-engineer",
        description="Build scalable REST APIs with Django, MySQL, Redis, and Celery.",
        company=company,
        posted_by=employer_user,
        category=category,
        department="Engineering",
        education_requirement="Bachelor's Degree",
        location="Bengaluru",
        job_type=JobType.FULL_TIME,
        work_mode=WorkMode.HYBRID,
        experience_min=2,
        experience_max=5,
        salary_min=15,
        salary_max=28,
        openings=3,
        status=JobStatus.ACTIVE,
        is_featured=True,
        is_approved=True,
        expires_at=timezone.now() + timedelta(days=30),
    )
    JobSkill.objects.create(job=job, skill=skill_python)
    JobSkill.objects.create(job=job, skill=skill_django)
    return job


@pytest.fixture
def closed_job(db, company, employer_user, category) -> Job:
    return Job.objects.create(
        title="Closed Legacy Java Developer",
        slug="closed-legacy-java-developer",
        description="This opening is closed and should reject new applications.",
        company=company,
        posted_by=employer_user,
        category=category,
        location="Mumbai",
        job_type=JobType.FULL_TIME,
        experience_min=1,
        experience_max=3,
        salary_min=8,
        salary_max=14,
        openings=1,
        status=JobStatus.CLOSED,
        is_approved=True,
        expires_at=timezone.now() + timedelta(days=20),
    )


@pytest.fixture
def expired_job(db, company, employer_user, category) -> Job:
    return Job.objects.create(
        title="Expired Frontend Engineer",
        slug="expired-frontend-engineer",
        description="This opening is past its expiration date.",
        company=company,
        posted_by=employer_user,
        category=category,
        location="Pune",
        job_type=JobType.REMOTE,
        work_mode=WorkMode.REMOTE,
        experience_min=0,
        experience_max=2,
        salary_min=6,
        salary_max=10,
        openings=1,
        status=JobStatus.ACTIVE,
        is_approved=True,
        expires_at=timezone.now() - timedelta(days=1),
    )


@pytest.fixture
def valid_pdf_file() -> SimpleUploadedFile:
    buf = BytesIO()
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.write(buf)
    return SimpleUploadedFile(
        "resume.pdf",
        buf.getvalue(),
        content_type="application/pdf",
    )


@pytest.fixture
def valid_docx_file() -> SimpleUploadedFile:
    buf = BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types></Types>")
        zf.writestr("word/document.xml", "<w:document></w:document>")
    return SimpleUploadedFile(
        "resume.docx",
        buf.getvalue(),
        content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    )
