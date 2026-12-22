"""Management command to backfill missing Company / EmployerProfile rows and recalculate completion."""
from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from companies.models import Company, EmployerProfile
from companies.selectors import get_or_create_employer_profile
from core.choices import UserRole


class Command(BaseCommand):
    help = "Backfill missing Company and EmployerProfile rows for employer users and recompute completion."

    def handle(self, *args, **options):
        created_count = 0
        updated_companies = 0

        employers = User.all_objects.filter(role=UserRole.EMPLOYER).order_by("id")
        for user in employers:
            had_profile = EmployerProfile.objects.filter(user=user).exists()
            with transaction.atomic():
                emp_profile = get_or_create_employer_profile(user)
                if not had_profile:
                    created_count += 1
                emp_profile.company.recalculate_completion(save=True)
                updated_companies += 1

        for company in Company.all_objects.all():
            company.recalculate_completion(save=True)

        self.stdout.write(
            self.style.SUCCESS(
                f"Backfill complete: {created_count} missing employer profile(s) created; "
                f"{updated_companies} employer company profile(s) recalculated."
            )
        )
