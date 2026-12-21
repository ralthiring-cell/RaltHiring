from django.contrib import admin

from .models import Education, JobSeekerProfile, Resume, WorkExperience


@admin.register(JobSeekerProfile)
class JobSeekerProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "location", "total_experience_years", "profile_completion", "is_open_to_work")
    search_fields = ("user__email", "headline", "location")


@admin.register(Education)
class EducationAdmin(admin.ModelAdmin):
    list_display = ("profile", "degree", "institution", "start_year", "end_year")


@admin.register(WorkExperience)
class WorkExperienceAdmin(admin.ModelAdmin):
    list_display = ("profile", "job_title", "company_name", "start_date", "end_date", "is_current")


@admin.register(Resume)
class ResumeAdmin(admin.ModelAdmin):
    list_display = ("profile", "title", "original_filename", "file_size", "is_primary", "created_at")
    list_filter = ("is_primary", "mime_type")
