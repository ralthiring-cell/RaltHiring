from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.text import slugify
import secrets

class UserProfile(models.Model):
    class Role(models.TextChoices):
        EMPLOYER = "employer", "Employer / Hiring Manager"
        RECRUITER = "recruiter", "Recruiter"
        CANDIDATE = "candidate", "Job Seeker"
        REFERRER = "referrer", "Referrer"
        COMPLIANCE = "compliance", "Compliance Officer"
        PLATFORM = "platform", "Platform / Trust & Safety"
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.CANDIDATE)
    organization = models.CharField(max_length=160, blank=True)
    skills = models.TextField(blank=True)
    resume_text = models.TextField(blank=True)
    verified_domain = models.BooleanField(default=False)
    quarantined = models.BooleanField(default=False)
    def __str__(self): return f"{self.user.username} ({self.role})"

class Requisition(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="requisitions")
    title = models.CharField(max_length=180)
    department = models.CharField(max_length=120, blank=True)
    headcount = models.PositiveIntegerField(default=1)
    budget_min = models.PositiveIntegerField()
    budget_max = models.PositiveIntegerField()
    description = models.TextField()
    required_skills = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    approval_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    def __str__(self): return self.title

class JobPosting(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PENDING = "pending_scan", "Pending safety scan"
        LIVE = "live", "Live"
        QUARANTINED = "quarantined", "Quarantined"
        CLOSED = "closed", "Closed"
    requisition = models.ForeignKey(Requisition, on_delete=models.SET_NULL, null=True, blank=True, related_name="postings")
    employer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="job_postings")
    title = models.CharField(max_length=180)
    company = models.CharField(max_length=160)
    location = models.CharField(max_length=160)
    employment_type = models.CharField(max_length=40, default="Full-time")
    salary_min = models.PositiveIntegerField(null=True, blank=True)
    salary_max = models.PositiveIntegerField(null=True, blank=True)
    description = models.TextField()
    required_skills = models.TextField(blank=True)
    external_url = models.URLField(blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    published_at = models.DateTimeField(null=True, blank=True)
    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = f"{slugify(self.title)[:150]}-{secrets.token_hex(3)}"
        super().save(*args, **kwargs)
    def __str__(self): return self.title

def generate_referral_code():
    return secrets.token_urlsafe(9)[:12]

class Referral(models.Model):
    job = models.ForeignKey(JobPosting, on_delete=models.CASCADE, related_name="referrals")
    referrer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="referrals")
    code = models.CharField(max_length=24, unique=True, default=generate_referral_code)
    candidate_email = models.EmailField(blank=True)
    notes = models.TextField(blank=True)
    bonus_eligible = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f"{self.code} → {self.job.title}"

class Application(models.Model):
    class Stage(models.TextChoices):
        APPLIED = "applied", "Applied"
        SCREENING = "screening", "ATS Screening"
        SHORTLISTED = "shortlisted", "Shortlisted"
        INTERVIEW = "interview", "Interview"
        OFFER = "offer", "Offer"
        VERIFICATION = "verification", "Compliance / Background"
        ONBOARDING = "onboarding", "Onboarding"
        HIRED = "hired", "Hired / Day 1 Complete"
        REJECTED = "rejected", "Rejected"
    job = models.ForeignKey(JobPosting, on_delete=models.CASCADE, related_name="applications")
    candidate = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="applications")
    referral = models.ForeignKey(Referral, on_delete=models.SET_NULL, null=True, blank=True)
    resume_text = models.TextField(blank=True)
    cover_letter = models.TextField(blank=True)
    match_score = models.PositiveSmallIntegerField(default=0)
    stage = models.CharField(max_length=24, choices=Stage.choices, default=Stage.APPLIED)
    offer_amount = models.PositiveIntegerField(null=True, blank=True)
    candidate_response = models.CharField(max_length=20, blank=True)
    interview_at = models.DateTimeField(null=True, blank=True)
    interview_notes = models.TextField(blank=True)
    right_to_work_verified = models.BooleanField(default=False)
    background_verified = models.BooleanField(default=False)
    onboarding_tasks = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    class Meta:
        unique_together = ("job", "candidate")
    def __str__(self): return f"{self.candidate.username} - {self.job.title}"

class StageTransitionLog(models.Model):
    application = models.ForeignKey(Application, on_delete=models.CASCADE, related_name="transitions")
    from_stage = models.CharField(max_length=24, blank=True)
    to_stage = models.CharField(max_length=24)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f"{self.application_id}: {self.from_stage} → {self.to_stage}"

class ComplianceRuleCheck(models.Model):
    subject_type = models.CharField(max_length=40)
    subject_id = models.PositiveIntegerField()
    rule = models.CharField(max_length=100)
    passed = models.BooleanField(default=False)
    detail = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    def __str__(self): return f"{self.rule}: {'pass' if self.passed else 'flag'}"

class FraudFlag(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        CLEARED = "cleared", "Cleared"
        QUARANTINED = "quarantined", "Quarantined"
    job = models.ForeignKey(JobPosting, on_delete=models.CASCADE, null=True, blank=True, related_name="fraud_flags")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True, related_name="fraud_flags")
    reason = models.CharField(max_length=180)
    score = models.PositiveSmallIntegerField(default=0)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)

class AuditLog(models.Model):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)
    action = models.CharField(max_length=100)
    object_type = models.CharField(max_length=60)
    object_id = models.PositiveIntegerField(null=True, blank=True)
    detail = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    class Meta: ordering = ["-created_at"]
