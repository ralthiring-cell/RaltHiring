"""Tests for single-resume-per-candidate replacement, strict validation, snapshots, isolation, and completion."""
from io import BytesIO
import re

from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
import pypdf
import pytest

from applications.models import Application
from profiles.models import JobSeekerProfile, Resume
from profiles.services import replace_resume


def _make_pdf(name: str = "cv.pdf", text_marker: str = "A", password: str | None = None) -> SimpleUploadedFile:
    buf = BytesIO()
    writer = pypdf.PdfWriter()
    writer.add_blank_page(width=200, height=200)
    writer.add_metadata({"/Title": text_marker})
    if password:
        writer.encrypt(password)
    writer.write(buf)
    return SimpleUploadedFile(name, buf.getvalue(), content_type="application/pdf")


@pytest.mark.django_db(transaction=True)
class TestSingleResumeManagement:
    def test_upload_replace_deletes_old_file_and_keeps_one_row_and_updates_completion(
        self, client, seeker_user
    ):
        client.force_login(seeker_user)
        profile = JobSeekerProfile.objects.get(user=seeker_user)
        initial_completion = profile.calculate_completion()

        # Empty state on /candidate/resume/
        empty_page = client.get("/candidate/resume/").content.decode("utf-8")
        assert "No resume uploaded yet" in empty_page
        assert "Uploading a new resume will replace your current one." in empty_page
        assert "Set as primary resume" not in empty_page

        # 1st upload (no title -> defaults to original filename; stored under resumes/<user_id>/<uuid>.pdf)
        pdf_a = _make_pdf("Resume_A.pdf", text_marker="VERSION_A")
        r1 = client.post("/candidate/resume/", {"title": "", "file": pdf_a}, follow=True)
        assert r1.status_code == 200
        assert "Resume uploaded successfully." in r1.content.decode("utf-8")
        assert Resume.objects.filter(profile=profile).count() == 1

        res1 = Resume.objects.get(profile=profile)
        old_path = res1.file.name
        assert res1.original_filename == "Resume_A.pdf"
        assert res1.title == "Resume_A.pdf"
        assert re.fullmatch(rf"resumes/{seeker_user.id}/[0-9a-f]{{32}}\.pdf", old_path)
        assert default_storage.exists(old_path)

        profile.refresh_from_db()
        assert profile.profile_completion == initial_completion + 10

        # 2nd upload replaces 1st row & deletes old file on disk after commit
        pdf_b = _make_pdf("../../evil/Resume_B.pdf", text_marker="VERSION_B")
        r2 = client.post("/candidate/resume/", {"title": "<b>Backend</b> CV", "file": pdf_b}, follow=True)
        assert r2.status_code == 200
        html2 = r2.content.decode("utf-8")
        assert "Resume uploaded. Your previous resume was replaced." in html2
        assert "My Resume" in html2
        assert "My Resumes (" not in html2
        assert Resume.objects.filter(profile=profile).count() == 1

        res2 = Resume.objects.get(profile=profile)
        new_path = res2.file.name
        assert new_path != old_path
        assert res2.original_filename == "Resume_B.pdf"
        assert res2.title == "Backend CV"
        assert not default_storage.exists(old_path)
        assert default_storage.exists(new_path)

        # Delete resume -> deletes file on disk and decreases completion by 10%
        del_resp = client.post("/candidate/resume/delete/", follow=True)
        assert del_resp.status_code == 200
        assert "Resume deleted." in del_resp.content.decode("utf-8")
        assert not Resume.objects.filter(profile=profile).exists()
        assert not default_storage.exists(new_path)
        profile.refresh_from_db()
        assert profile.profile_completion == initial_completion

    def test_failed_validation_keeps_old_resume_untouched(self, client, seeker_user):
        client.force_login(seeker_user)
        profile = JobSeekerProfile.objects.get(user=seeker_user)
        valid = _make_pdf("Valid_CV.pdf", text_marker="VALID")
        replace_resume(seeker_user, valid, "Valid CV")
        existing = Resume.objects.get(profile=profile)
        existing_path = existing.file.name

        # 1. Corrupt PDF
        corrupt = SimpleUploadedFile("corrupt.pdf", b"%PDF-1.4\ngarbage-not-xref", content_type="application/pdf")
        r_corrupt = client.post("/candidate/resume/", {"file": corrupt})
        assert r_corrupt.status_code == 200
        assert "Corrupt or unreadable PDF" in r_corrupt.content.decode("utf-8")

        # 2. Password-protected PDF
        locked = _make_pdf("locked.pdf", text_marker="LOCKED", password="secret")
        r_locked = client.post("/candidate/resume/", {"file": locked})
        assert r_locked.status_code == 200
        assert "Password-protected PDF" in r_locked.content.decode("utf-8")

        # 3. Spoofed MIME (plain text named .pdf)
        spoofed = SimpleUploadedFile("spoof.pdf", b"Just plain text", content_type="application/pdf")
        r_spoof = client.post("/candidate/resume/", {"file": spoofed})
        assert r_spoof.status_code == 200

        # 4. Empty file
        empty = SimpleUploadedFile("empty.pdf", b"", content_type="application/pdf")
        r_empty = client.post("/candidate/resume/", {"file": empty})
        assert r_empty.status_code == 200

        # Original resume row and physical file are completely untouched
        existing.refresh_from_db()
        assert existing.file.name == existing_path
        assert default_storage.exists(existing_path)

    def test_unique_constraint_blocks_duplicate_resume_rows(self, seeker_user):
        profile = JobSeekerProfile.objects.get(user=seeker_user)
        replace_resume(seeker_user, _make_pdf("One.pdf"), "One")
        with pytest.raises(IntegrityError):
            Resume.objects.create(
                profile=profile,
                title="Duplicate",
                file="resumes/1/dup.pdf",
                original_filename="dup.pdf",
                file_size=100,
                mime_type="application/pdf",
            )

    def test_application_snapshot_preserved_when_resume_replaced_or_deleted(
        self, client, auth_client, seeker_user, employer_user, active_job
    ):
        # Candidate without a resume cannot apply
        no_res_resp = auth_client.post(
            f"/api/v1/jobs/{active_job.id}/apply/",
            {"cover_note": "Trying without resume"},
            format="json",
        )
        assert no_res_resp.status_code == 400
        assert "Upload your resume to apply." in no_res_resp.json()["message"]

        # Upload Resume B, apply to job -> snapshot created with B's bytes
        pdf_b = _make_pdf("Resume_B.pdf", text_marker="SNAPSHOT_B")
        b_bytes = pdf_b.read()
        pdf_b.seek(0)
        replace_resume(seeker_user, pdf_b, "Resume B")

        apply_resp = auth_client.post(
            f"/api/v1/jobs/{active_job.id}/apply/",
            {"cover_note": "Applying with Resume B"},
            format="json",
        )
        assert apply_resp.status_code == 201
        app = Application.objects.get(job=active_job, applicant=seeker_user)
        assert app.resume_original_filename == "Resume_B.pdf"
        assert app.resume_snapshot.name.startswith(f"applications/{app.id}/")

        # Now candidate replaces resume with Resume C, then deletes it entirely
        pdf_c = _make_pdf("Resume_C.pdf", text_marker="NEW_C")
        replace_resume(seeker_user, pdf_c, "Resume C")
        profile = JobSeekerProfile.objects.get(user=seeker_user)
        Resume.objects.get(profile=profile).delete()

        # Employer downloads snapshot -> still gets exact Resume B bytes!
        client.force_login(employer_user)
        dl = client.get(f"/employer/applicants/{app.id}/resume/")
        assert dl.status_code == 200
        downloaded_bytes = b"".join(dl.streaming_content)
        assert downloaded_bytes == b_bytes
        assert 'filename="Resume_B.pdf"' in dl["Content-Disposition"]

    def test_another_user_cannot_download_my_resume(
        self, client, seeker_user, second_seeker_user, employer_user
    ):
        res = replace_resume(seeker_user, _make_pdf("Secret_CV.pdf"), "Secret")

        # Owner can download
        client.force_login(seeker_user)
        ok = client.get("/candidate/resume/download/")
        assert ok.status_code == 200

        # Another candidate gets 404 on both SSR & API
        client.force_login(second_seeker_user)
        assert client.get("/candidate/resume/download/").status_code == 404
        assert client.get(f"/api/v1/profiles/me/resumes/{res.id}/download/").status_code in (401, 404)

        # Employer gets 403 on candidate resume download
        client.force_login(employer_user)
        assert client.get("/candidate/resume/download/").status_code == 403

    def test_resume_upload_rate_limit(self, client, seeker_user):
        client.force_login(seeker_user)
        for idx in range(10):
            resp = client.post(
                "/candidate/resume/",
                {"file": _make_pdf(f"cv_{idx}.pdf")},
                follow=True,
            )
            assert resp.status_code == 200

        blocked = client.post(
            "/candidate/resume/",
            {"file": _make_pdf("cv_11.pdf")},
            follow=True,
        )
        assert "Upload rate limit exceeded" in blocked.content.decode("utf-8")
