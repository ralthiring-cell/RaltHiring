"""Signals for auto-creating profiles on signup and recalculating profile completion."""
from django.conf import settings
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from core.choices import UserRole

from .models import Education, JobSeekerProfile, Resume, WorkExperience


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_job_seeker_profile_on_create(sender, instance, created: bool, **kwargs):
    """Auto-create JobSeekerProfile when a new Job Seeker user is created."""
    if created and instance.role == UserRole.JOB_SEEKER:
        profile, _ = JobSeekerProfile.objects.get_or_create(user=instance)
        profile.recalculate_completion(save=True)


@receiver(post_save, sender=JobSeekerProfile)
def recalc_completion_on_profile_save(sender, instance: JobSeekerProfile, **kwargs):
    """Keep profile_completion updated whenever profile fields change."""
    instance.recalculate_completion(save=True)


@receiver([post_save, post_delete], sender=Education)
@receiver([post_save, post_delete], sender=WorkExperience)
@receiver([post_save, post_delete], sender=Resume)
def recalc_completion_on_child_change(sender, instance, **kwargs):
    """Recalculate profile completion when education, experience, or resume changes."""
    profile = getattr(instance, "profile", None)
    if profile is not None:
        profile.recalculate_completion(save=True)


@receiver(m2m_changed, sender=JobSeekerProfile.skills.through)
def recalc_completion_on_skills_change(sender, instance: JobSeekerProfile, action: str, **kwargs):
    """Recalculate profile completion when skills M2M links change."""
    if action in ("post_add", "post_remove", "post_clear"):
        instance.recalculate_completion(save=True)
