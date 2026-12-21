"""Business logic services for job seeker profile, skills, education, experience, and resumes."""
import os

from django.db import transaction
from django.shortcuts import get_object_or_404

from core.utils import unique_slugify
from jobs.models import Skill

from .models import Education, JobSeekerProfile, Resume, WorkExperience
from .selectors import calculate_profile_completion, get_or_create_seeker_profile


def refresh_profile_completion(profile: JobSeekerProfile) -> int:
    """Recalculate and persist profile_completion score."""
    return profile.recalculate_completion(save=True)


@transaction.atomic
def update_seeker_profile(*, user, validated_data: dict) -> JobSeekerProfile:
    """Update seeker user basic fields and profile attributes."""
    profile = get_or_create_seeker_profile(user)
    user_changed = False
    for attr in ("first_name", "last_name", "phone"):
        if attr in validated_data:
            setattr(user, attr, validated_data.pop(attr))
            user_changed = True
    if user_changed:
        if "first_name" in validated_data or "last_name" in validated_data or user.first_name or user.last_name:
            user.full_name = f"{user.first_name} {user.last_name}".strip()[:50]
        user.save()

    skill_names = validated_data.pop("skill_names", None)
    if "current_city" in validated_data and "location" not in validated_data:
        validated_data["location"] = validated_data["current_city"]
    elif "location" in validated_data and "current_city" not in validated_data:
        validated_data["current_city"] = validated_data["location"]

    profile_changed = False
    for attr, val in validated_data.items():
        setattr(profile, attr, val)
        profile_changed = True
    if profile_changed:
        profile.save()

    if skill_names is not None:
        sync_seeker_skills(profile=profile, skill_names=skill_names)
    else:
        refresh_profile_completion(profile)

    return get_or_create_seeker_profile(user)


@transaction.atomic
def sync_seeker_skills(*, profile: JobSeekerProfile, skill_names: list[str]) -> JobSeekerProfile:
    """Attach/replace normalized skills on seeker profile."""
    skills = []
    for name in skill_names:
        clean_name = name.strip()
        if not clean_name:
            continue
        skill = Skill.objects.filter(name__iexact=clean_name).first()
        if skill is None:
            skill = Skill.objects.create(
                name=clean_name[:80],
                slug=unique_slugify(Skill, clean_name, max_length=100),
            )
        skills.append(skill)
    profile.skills.set(skills)
    refresh_profile_completion(profile)
    return profile


@transaction.atomic
def add_seeker_skill(*, profile: JobSeekerProfile, skill_name: str) -> JobSeekerProfile:
    clean_name = skill_name.strip()
    skill = Skill.objects.filter(name__iexact=clean_name).first()
    if skill is None:
        skill = Skill.objects.create(
            name=clean_name[:80],
            slug=unique_slugify(Skill, clean_name, max_length=100),
        )
    profile.skills.add(skill)
    refresh_profile_completion(profile)
    return profile


@transaction.atomic
def remove_seeker_skill(*, profile: JobSeekerProfile, skill_id: int) -> None:
    skill = get_object_or_404(Skill, pk=skill_id)
    profile.skills.remove(skill)
    refresh_profile_completion(profile)


@transaction.atomic
def create_education(*, profile: JobSeekerProfile, validated_data: dict) -> Education:
    edu = Education.objects.create(profile=profile, **validated_data)
    refresh_profile_completion(profile)
    return edu


@transaction.atomic
def update_education(*, profile: JobSeekerProfile, edu_id: int, validated_data: dict) -> Education:
    edu = get_object_or_404(Education, pk=edu_id, profile=profile)
    for attr, val in validated_data.items():
        setattr(edu, attr, val)
    edu.save()
    refresh_profile_completion(profile)
    return edu


@transaction.atomic
def delete_education(*, profile: JobSeekerProfile, edu_id: int) -> None:
    edu = get_object_or_404(Education, pk=edu_id, profile=profile)
    edu.delete()
    refresh_profile_completion(profile)


@transaction.atomic
def create_experience(*, profile: JobSeekerProfile, validated_data: dict) -> WorkExperience:
    exp = WorkExperience.objects.create(profile=profile, **validated_data)
    refresh_profile_completion(profile)
    return exp


@transaction.atomic
def update_experience(*, profile: JobSeekerProfile, exp_id: int, validated_data: dict) -> WorkExperience:
    exp = get_object_or_404(WorkExperience, pk=exp_id, profile=profile)
    for attr, val in validated_data.items():
        setattr(exp, attr, val)
    exp.save()
    refresh_profile_completion(profile)
    return exp


@transaction.atomic
def delete_experience(*, profile: JobSeekerProfile, exp_id: int) -> None:
    exp = get_object_or_404(WorkExperience, pk=exp_id, profile=profile)
    exp.delete()
    refresh_profile_completion(profile)


@transaction.atomic
def upload_resume(*, profile: JobSeekerProfile, uploaded_file, title: str, is_primary: bool = True) -> Resume:
    """Persist a validated resume upload and update primary flag."""
    if is_primary or not profile.resumes.exists():
        Resume.objects.filter(profile=profile, is_primary=True).update(is_primary=False)
        is_primary = True

    orig_name = os.path.basename(uploaded_file.name or "resume.pdf")[:255]
    resume = Resume.objects.create(
        profile=profile,
        title=title or os.path.splitext(orig_name)[0][:150],
        file=uploaded_file,
        original_filename=orig_name,
        file_size=uploaded_file.size,
        mime_type=(getattr(uploaded_file, "content_type", "") or "application/octet-stream")[:120],
        is_primary=is_primary,
    )
    refresh_profile_completion(profile)
    return resume


@transaction.atomic
def set_primary_resume(*, profile: JobSeekerProfile, resume_id: int) -> Resume:
    resume = get_object_or_404(Resume, pk=resume_id, profile=profile)
    Resume.objects.filter(profile=profile, is_primary=True).update(is_primary=False)
    resume.is_primary = True
    resume.save(update_fields=["is_primary", "updated_at"])
    return resume


@transaction.atomic
def delete_resume(*, profile: JobSeekerProfile, resume_id: int) -> None:
    resume = get_object_or_404(Resume, pk=resume_id, profile=profile)
    was_primary = resume.is_primary
    resume.is_primary = False
    resume.save(update_fields=["is_primary", "updated_at"])
    resume.delete()
    if was_primary:
        next_resume = profile.resumes.first()
        if next_resume:
            next_resume.is_primary = True
            next_resume.save(update_fields=["is_primary", "updated_at"])
    refresh_profile_completion(profile)
