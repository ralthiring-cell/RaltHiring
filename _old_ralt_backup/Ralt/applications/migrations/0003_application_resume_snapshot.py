import os
import uuid

from django.core.files.base import ContentFile
from django.db import migrations, models

import applications.models


def copy_existing_resumes_to_snapshots(apps, schema_editor):
    Application = apps.get_model("applications", "Application")
    for app in Application.objects.select_related("resume").exclude(resume__isnull=True):
        res = app.resume
        if not res:
            continue
        app.resume_original_filename = res.original_filename or os.path.basename(res.file.name or "resume.pdf")
        app.resume_mime_type = res.mime_type or "application/pdf"
        app.resume_file_size = res.file_size or 0
        if res.file:
            try:
                with res.file.open("rb") as fh:
                    data = fh.read()
                _, ext = os.path.splitext(app.resume_original_filename)
                snap_name = f"{uuid.uuid4().hex}{ext.lower() or '.pdf'}"
                app.resume_snapshot.save(snap_name, ContentFile(data), save=False)
            except FileNotFoundError:
                pass
        app.save(
            update_fields=[
                "resume_snapshot",
                "resume_original_filename",
                "resume_mime_type",
                "resume_file_size",
            ]
        )


class Migration(migrations.Migration):

    dependencies = [
        ("applications", "0002_application_match_score_application_viewed_at"),
        ("profiles", "0003_jobseekerprofile_current_city_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="application",
            name="resume_file_size",
            field=models.PositiveIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="application",
            name="resume_mime_type",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
        migrations.AddField(
            model_name="application",
            name="resume_original_filename",
            field=models.CharField(blank=True, default="", max_length=255),
        ),
        migrations.AddField(
            model_name="application",
            name="resume_snapshot",
            field=models.FileField(
                blank=True,
                null=True,
                upload_to=applications.models.application_resume_snapshot_path,
            ),
        ),
        migrations.RunPython(copy_existing_resumes_to_snapshots, migrations.RunPython.noop),
        migrations.RemoveField(
            model_name="application",
            name="resume",
        ),
    ]
