"""Idempotent management command to migrate local media & private resumes to S3."""

from __future__ import annotations

from pathlib import Path

from django.conf import settings
from django.core.files.base import File
from django.core.management.base import BaseCommand, CommandError

from core.storage import get_private_storage, get_public_storage, use_s3_storage


class Command(BaseCommand):
    help = "Upload local MEDIA_ROOT (public) and PRIVATE_MEDIA_ROOT (private) files to S3-compatible storage."

    def add_arguments(self, parser) -> None:
        parser.add_argument("--dry-run", action="store_true", help="List files without uploading.")
        parser.add_argument(
            "--scope",
            choices=["all", "public", "private"],
            default="all",
            help="Which storage root to migrate.",
        )

    def handle(self, *args, **options) -> None:
        dry_run: bool = options["dry_run"]
        scope: str = options["scope"]

        if not dry_run and not use_s3_storage():
            raise CommandError(
                "S3 storage is not enabled. Set FEATURE_S3_STORAGE=True and AWS_STORAGE_BUCKET_NAME."
            )

        migrated = 0
        skipped = 0

        if scope in {"all", "public"}:
            m, s = self._sync_dir(Path(settings.MEDIA_ROOT), get_public_storage(), "public", dry_run)
            migrated += m
            skipped += s

        if scope in {"all", "private"}:
            m, s = self._sync_dir(
                Path(settings.PRIVATE_MEDIA_ROOT), get_private_storage(), "private", dry_run
            )
            migrated += m
            skipped += s

        self.stdout.write(
            self.style.SUCCESS(
                f"{'DRY RUN ' if dry_run else ''}Done: {migrated} uploaded, {skipped} already present."
            )
        )

    def _sync_dir(self, root: Path, storage, label: str, dry_run: bool) -> tuple[int, int]:
        if not root.exists():
            self.stdout.write(f"[{label}] Directory missing ({root}), skipping.")
            return 0, 0
        uploaded = 0
        skipped = 0
        for file_path in sorted(p for p in root.rglob("*") if p.is_file()):
            rel_key = file_path.relative_to(root).as_posix()
            if dry_run:
                self.stdout.write(f"[DRY {label}] Would upload: {rel_key}")
                uploaded += 1
                continue
            if storage.exists(rel_key):
                skipped += 1
                continue
            with file_path.open("rb") as fh:
                storage.save(rel_key, File(fh))
            uploaded += 1
            self.stdout.write(f"[{label}] Uploaded: {rel_key}")
        return uploaded, skipped
