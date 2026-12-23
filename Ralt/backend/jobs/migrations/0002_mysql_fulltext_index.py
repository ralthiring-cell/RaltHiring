"""Add MySQL 8 FULLTEXT index on jobs_job (title, description) — reversible & vendor-guarded."""

from django.db import migrations


def add_fulltext_index(apps, schema_editor) -> None:
    if schema_editor.connection.vendor != "mysql":
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(1)
            FROM information_schema.statistics
            WHERE table_schema = DATABASE()
              AND table_name = 'jobs_job'
              AND index_name = 'ft_job_title_desc'
            """
        )
        exists = cursor.fetchone()[0] > 0
        if not exists:
            cursor.execute(
                "ALTER TABLE jobs_job ADD FULLTEXT INDEX ft_job_title_desc (title, description)"
            )


def drop_fulltext_index(apps, schema_editor) -> None:
    if schema_editor.connection.vendor != "mysql":
        return
    with schema_editor.connection.cursor() as cursor:
        cursor.execute(
            """
            SELECT COUNT(1)
            FROM information_schema.statistics
            WHERE table_schema = DATABASE()
              AND table_name = 'jobs_job'
              AND index_name = 'ft_job_title_desc'
            """
        )
        exists = cursor.fetchone()[0] > 0
        if exists:
            cursor.execute("ALTER TABLE jobs_job DROP INDEX ft_job_title_desc")


class Migration(migrations.Migration):
    dependencies = [
        ("jobs", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(add_fulltext_index, reverse_code=drop_fulltext_index),
    ]
