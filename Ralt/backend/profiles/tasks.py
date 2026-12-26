"""Celery tasks for asynchronous resume parsing (extracting skills & experience hints)."""

from __future__ import annotations

import logging
import re
import zipfile
from xml.etree import ElementTree

from celery import shared_task

from core.models import Skill
from profiles.models import Resume

logger = logging.getLogger("hirehub.resume_parser")

YEARS_EXP_RE = re.compile(r"\b(\d{1,2}(?:\.\d)?)\s*\+?\s*(?:years?|yrs?)\b", re.IGNORECASE)


def _extract_text_from_resume(resume: Resume) -> str:
    """Extract plain text from PDF or DOCX bytes using storage-agnostic file.open()."""
    if resume.mime_type == "application/pdf" or resume.original_filename.lower().endswith(".pdf"):
        try:
            from pypdf import PdfReader

            with resume.file.open("rb") as fh:
                reader = PdfReader(fh)
                return "\n".join(page.extract_text() or "" for page in reader.pages[:10])
        except Exception:
            logger.warning("PDF text extraction failed for resume_id=%s", resume.id)
            return ""
    if resume.original_filename.lower().endswith(".docx"):
        try:
            with resume.file.open("rb") as fh:
                with zipfile.ZipFile(fh) as zf:
                    xml_bytes = zf.read("word/document.xml")
            root = ElementTree.fromstring(xml_bytes)  # noqa: S314
            return " ".join(elem.text for elem in root.iter() if elem.text)
        except Exception:
            logger.warning("DOCX text extraction failed for resume_id=%s", resume.id)
            return ""
    return ""


@shared_task(name="profiles.parse_resume_task")
def parse_resume_task(resume_id: int) -> dict:
    """Parse an uploaded resume to extract known skill matches and experience estimate."""
    resume = Resume.objects.filter(pk=resume_id).first()
    if resume is None:
        return {"status": "missing", "resume_id": resume_id}

    resume.parse_status = Resume.ParseStatus.PROCESSING
    resume.save(update_fields=["parse_status", "updated_at"])

    try:
        text = _extract_text_from_resume(resume)
        lowered = text.lower()
        matched_skills = [
            name
            for name in Skill.objects.filter(is_active=True).values_list("name", flat=True)
            if re.search(rf"\b{re.escape(name.lower())}\b", lowered)
        ]
        years_matches = [float(m) for m in YEARS_EXP_RE.findall(text) if float(m) <= 45]
        estimated_years = max(years_matches) if years_matches else None

        parsed = {
            "matched_skills": sorted(matched_skills)[:30],
            "estimated_experience_years": estimated_years,
            "character_count": len(text),
        }
        resume.parsed_data = parsed
        resume.parse_status = Resume.ParseStatus.DONE
        resume.save(update_fields=["parsed_data", "parse_status", "updated_at"])
        return {"status": "done", "resume_id": resume_id, **parsed}
    except Exception:
        logger.exception("Resume parsing failed for resume_id=%s", resume_id)
        resume.parse_status = Resume.ParseStatus.FAILED
        resume.save(update_fields=["parse_status", "updated_at"])
        return {"status": "failed", "resume_id": resume_id}
