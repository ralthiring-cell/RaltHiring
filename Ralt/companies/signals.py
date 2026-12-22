"""Signals for auto-creating Company/EmployerProfile on signup and recalculating completion."""
from django.conf import settings
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from core.choices import ApprovalStatus, CompanyVerificationStatus, UserRole
from core.utils import unique_slugify
from jobs.models import Job

from .models import Company, EmployerProfile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_employer_profile_and_completion_on_user_save(sender, instance, created: bool, **kwargs):
    """Safety net: ensure every Employer user has a Company + EmployerProfile and updated completion."""
    if instance.role != UserRole.EMPLOYER:
        return

    if created and getattr(instance, "_skip_employer_signal", False):
        return

    profile = EmployerProfile.objects.select_related("company").filter(user=instance).first()
    if profile is None:
        base_name = (
            (instance.full_name or f"{instance.first_name} {instance.last_name}").strip()
            or instance.email.split("@", 1)[0]
        )
        comp_name = f"{base_name}'s Company"[:150]
        if Company.all_objects.filter(name__iexact=comp_name).exists():
            comp_name = f"{base_name[:120]} Company #{instance.pk}"
        company = Company.objects.create(
            name=comp_name,
            slug=unique_slugify(Company, comp_name, max_length=190),
            approval_status=ApprovalStatus.APPROVED,
            is_verified=False,
            verification_status=CompanyVerificationStatus.PENDING,
        )
        profile = EmployerProfile.objects.create(
            user=instance,
            company=company,
            designation="",
            is_primary_contact=True,
        )
    profile.company.recalculate_completion(save=True)


@receiver(post_save, sender=Company)
def recalc_completion_on_company_save(sender, instance: Company, **kwargs):
    """Keep Company.profile_completion accurate whenever Company fields are saved."""
    instance.recalculate_completion(save=True)


@receiver([post_save, post_delete], sender=EmployerProfile)
def recalc_completion_on_employer_profile_change(sender, instance: EmployerProfile, **kwargs):
    """Recalculate Company.profile_completion when EmployerProfile changes."""
    if instance.company_id:
        instance.company.recalculate_completion(save=True)


@receiver([post_save, post_delete], sender=Job)
def recalc_completion_on_job_change(sender, instance: Job, **kwargs):
    """Recalculate Company.profile_completion when jobs are posted or deleted."""
    if instance.company_id:
        instance.company.recalculate_completion(save=True)
