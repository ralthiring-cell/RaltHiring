from django.contrib import admin

from .models import Company, CompanyReview, EmployerProfile


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("name", "industry", "headquarters", "approval_status", "is_verified", "is_deleted")
    list_filter = ("approval_status", "is_verified", "industry", "is_deleted")
    search_fields = ("name", "headquarters", "industry")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(EmployerProfile)
class EmployerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "company", "designation", "is_primary_contact")
    search_fields = ("user__email", "company__name", "designation")


@admin.register(CompanyReview)
class CompanyReviewAdmin(admin.ModelAdmin):
    list_display = ("company", "reviewer", "rating", "title", "is_approved", "created_at")
    list_filter = ("rating", "is_approved", "employment_status")
    search_fields = ("company__name", "reviewer__email", "title")
