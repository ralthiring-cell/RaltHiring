"""Management command to backfill JobSeekerProfile rows for existing candidate users."""
from django.core.management.base import BaseCommand

from accounts.models import User
from core.choices import UserRole
from profiles.models import JobSeekerProfile


class Command(BaseCommand):
    help = "Create missing JobSeekerProfile records for existing job_seeker users and refresh completion scores."

    def handle(self, *args, **options):
        created_count = 0
        updated_count = 0
        for user in User.objects.filter(role=UserRole.JOB_SEEKER):
            profile, created = JobSeekerProfile.objects.get_or_create(user=user)
            profile.recalculate_completion(save=True)
            if created:
                created_count += 1
            else:
                updated_count += 1
        self.stdout.write(
            self.style.SUCCESS(
                f"Done. Created {created_count} missing profiles; refreshed {updated_count} existing profiles."
            )
        )
