from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import AuditLog, User, VerificationToken


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("email", "full_name", "mobile", "role", "is_email_verified", "is_active", "is_deleted", "created_at")
    list_filter = ("role", "is_email_verified", "is_mobile_verified", "is_active", "is_deleted")
    search_fields = ("email", "full_name", "first_name", "last_name", "mobile", "phone")
    ordering = ("-created_at",)
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Personal info", {"fields": ("full_name", "first_name", "last_name", "mobile", "phone", "role")}),
        ("Status & Security", {"fields": ("is_email_verified", "is_mobile_verified", "is_active", "is_staff", "is_superuser", "failed_login_attempts", "locked_until", "last_login_ip", "is_deleted")}),
        ("Permissions", {"fields": ("groups", "user_permissions")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("email", "first_name", "last_name", "role", "password1", "password2"),
            },
        ),
    )

    def get_queryset(self, request):
        return User.all_objects.get_queryset()


@admin.register(VerificationToken)
class VerificationTokenAdmin(admin.ModelAdmin):
    list_display = ("user", "purpose", "expires_at", "used_at", "created_at")
    list_filter = ("purpose",)
    search_fields = ("user__email",)


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ("action", "actor", "target_type", "target_id", "ip_address", "created_at")
    list_filter = ("action", "target_type")
    search_fields = ("actor__email", "action", "target_id")
    readonly_fields = ("actor", "action", "target_type", "target_id", "ip_address", "user_agent", "metadata", "created_at")
