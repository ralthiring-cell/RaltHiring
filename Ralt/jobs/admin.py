from django.contrib import admin

from .models import Job, JobAlert, JobCategory, JobSkill, SavedJob, SearchHistory, Skill


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "created_at")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


@admin.register(JobCategory)
class JobCategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "is_active")
    list_filter = ("is_active",)
    prepopulated_fields = {"slug": ("name",)}


class JobSkillInline(admin.TabularInline):
    model = JobSkill
    extra = 1


@admin.register(Job)
class JobAdmin(admin.ModelAdmin):
    list_display = ("title", "company", "category", "location", "job_type", "status", "is_featured", "is_approved", "posted_at")
    list_filter = ("status", "is_featured", "is_approved", "job_type", "work_mode", "category")
    search_fields = ("title", "company__name", "location")
    inlines = (JobSkillInline,)


@admin.register(SavedJob)
class SavedJobAdmin(admin.ModelAdmin):
    list_display = ("user", "job", "saved_at")


@admin.register(SearchHistory)
class SearchHistoryAdmin(admin.ModelAdmin):
    list_display = ("keyword", "location", "user", "results_count", "searched_at")


@admin.register(JobAlert)
class JobAlertAdmin(admin.ModelAdmin):
    list_display = ("name", "user", "keyword", "location", "frequency", "is_active", "last_sent_at")
    list_filter = ("frequency", "is_active")
