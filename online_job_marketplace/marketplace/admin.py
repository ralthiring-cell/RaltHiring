from django.contrib import admin
from .models import (UserProfile, Requisition, JobPosting, Referral, Application,
                     StageTransitionLog, ComplianceRuleCheck, FraudFlag, AuditLog)
@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "role", "organization", "verified_domain", "quarantined")
    list_filter = ("role", "verified_domain", "quarantined")
@admin.register(JobPosting)
class JobPostingAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "employer", "status", "created_at")
    list_filter = ("status", "employment_type")
@admin.register(Application)
class ApplicationAdmin(admin.ModelAdmin):
    list_display = ("job", "candidate", "stage", "match_score", "updated_at")
    list_filter = ("stage",)
for model in (Requisition, Referral, StageTransitionLog, ComplianceRuleCheck, FraudFlag, AuditLog):
    admin.site.register(model)
