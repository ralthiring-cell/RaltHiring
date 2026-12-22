"""Shared choice enums across RaltHiring domain models."""
from django.db import models


class UserRole(models.TextChoices):
    JOB_SEEKER = "job_seeker", "Job Seeker"
    EMPLOYER = "employer", "Employer"
    ADMIN = "admin", "Admin"


class JobType(models.TextChoices):
    FULL_TIME = "full-time", "Full Time"
    PART_TIME = "part-time", "Part Time"
    REMOTE = "remote", "Remote"
    HYBRID = "hybrid", "Hybrid"
    INTERNSHIP = "internship", "Internship"
    CONTRACT = "contract", "Contract"


class WorkMode(models.TextChoices):
    ON_SITE = "on-site", "On-site"
    HYBRID = "hybrid", "Hybrid"
    REMOTE = "remote", "Remote"


class JobStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    PENDING_REVIEW = "pending_review", "Pending review"
    ACTIVE = "active", "Active"
    CLOSED = "closed", "Closed"
    EXPIRED = "expired", "Expired"


class CompanyVerificationStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    VERIFIED = "verified", "Verified"
    REJECTED = "rejected", "Rejected"


class CompanySizeChoices(models.TextChoices):
    SIZE_1_10 = "1-10", "1-10 employees"
    SIZE_11_50 = "11-50", "11-50 employees"
    SIZE_51_200 = "51-200", "51-200 employees"
    SIZE_201_500 = "201-500", "201-500 employees"
    SIZE_501_1000 = "501-1000", "501-1,000 employees"
    SIZE_1001_5000 = "1001-5000", "1,001-5,000 employees"
    SIZE_5000_PLUS = "5000+", "5,000+ employees"


class ApplicationStatus(models.TextChoices):
    APPLIED = "applied", "Applied"
    VIEWED = "viewed", "Viewed"
    SHORTLISTED = "shortlisted", "Shortlisted"
    INTERVIEW = "interview", "Interview"
    REJECTED = "rejected", "Rejected"
    HIRED = "hired", "Hired"
    WITHDRAWN = "withdrawn", "Withdrawn"


class ApprovalStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    APPROVED = "approved", "Approved"
    BANNED = "banned", "Banned"


class NoticePeriod(models.TextChoices):
    IMMEDIATE = "immediate", "Immediate"
    FIFTEEN_DAYS = "15_days", "15 Days"
    THIRTY_DAYS = "30_days", "30 Days"
    SIXTY_DAYS = "60_days", "60 Days"
    NINETY_DAYS = "90_days", "90 Days"


class Currency(models.TextChoices):
    INR = "INR", "INR"
    USD = "USD", "USD"
    EUR = "EUR", "EUR"


class NotificationType(models.TextChoices):
    APPLICATION_SUBMITTED = "application_submitted", "Application Submitted"
    APPLICATION_STATUS = "application_status", "Application Status"
    JOB_ALERT = "job_alert", "Job Alert"
    COMPANY_MODERATION = "company_moderation", "Company Moderation"
    SYSTEM = "system", "System"


class AlertFrequency(models.TextChoices):
    DAILY = "daily", "Daily"
    WEEKLY = "weekly", "Weekly"
