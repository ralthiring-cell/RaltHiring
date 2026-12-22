from django.db import migrations, models
import django.db.models.deletion

import profiles.models


def deduplicate_candidate_resumes(apps, schema_editor):
    """Keep at most one resume per profile (prefer primary, else newest) and delete extra rows + files."""
    Resume = apps.get_model("profiles", "Resume")

    def _safe_delete_file(res):
        if res.file and res.file.name:
            try:
                res.file.storage.delete(res.file.name)
            except FileNotFoundError:
                pass
            except Exception:
                pass

    # Remove soft-deleted rows first
    for stale in Resume.objects.filter(is_deleted=True):
        _safe_delete_file(stale)
        stale.delete()

    # Deduplicate remaining rows by profile_id
    seen_profiles = set()
    for res in Resume.objects.order_by("profile_id", "-is_primary", "-created_at", "-id"):
        if res.profile_id in seen_profiles:
            _safe_delete_file(res)
            res.delete()
        else:
            seen_profiles.add(res.profile_id)


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0003_application_resume_snapshot"),
        ("profiles", "0003_jobseekerprofile_current_city_and_more"),
    ]

    operations = [
        migrations.RunPython(deduplicate_candidate_resumes, migrations.RunPython.noop),
        migrations.AlterModelOptions(
            name="resume",
            options={"ordering": ["-created_at"]},
        ),
        migrations.RemoveField(
            model_name="resume",
            name="deleted_at",
        ),
        migrations.RemoveField(
            model_name="resume",
            name="is_deleted",
        ),
        migrations.RemoveField(
            model_name="resume",
            name="is_primary",
        ),
        migrations.AlterField(
            model_name="resume",
            name="profile",
            field=models.OneToOneField(
                on_delete=django.db.models.deletion.CASCADE,
                related_name="resume",
                to="profiles.jobseekerprofile",
            ),
        ),
        migrations.AlterField(
            model_name="resume",
            name="title",
            field=models.CharField(max_length=100),
        ),
    ]
