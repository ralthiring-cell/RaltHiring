"""Add MySQL FULLTEXT index on jobs(title, description) when using MySQL backend."""
from django.db import migrations


def create_fulltext_index(apps, schema_editor):
    if schema_editor.connection.vendor == "mysql":
        schema_editor.execute(
            "CREATE FULLTEXT INDEX idx_jobs_fulltext ON jobs (title, description);"
        )


def drop_fulltext_index(apps, schema_editor):
    if schema_editor.connection.vendor == "mysql":
        schema_editor.execute(
            "ALTER TABLE jobs DROP INDEX idx_jobs_fulltext;"
        )


class Migration(migrations.Migration):
    atomic = False

    dependencies = [
        ("jobs", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(create_fulltext_index, reverse_code=drop_fulltext_index),
    ]
