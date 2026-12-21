"""RaltHiring page views (public pages, auth pages, and dynamic candidate/employer portals)."""
from django.contrib import messages
from django.contrib.auth import logout as django_logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from applications.models import Application
from core.decorators import candidate_required
from jobs.models import SavedJob, Skill
from notifications.models import Notification
from profiles.forms import (
    CandidateProfileEditForm,
    EducationForm,
    ResumeUploadForm,
    WorkExperienceForm,
)
from profiles.models import Education, WorkExperience
from profiles.selectors import get_or_create_seeker_profile
from profiles.services import (
    delete_resume,
    set_primary_resume,
    sync_seeker_skills,
    upload_resume,
)


def home(request):
    return render(request, "public/home.html")


# Kept for compatibility with the original RaltHiring skeleton route.
index = home


def jobs(request):
    return render(request, "public/jobs.html")


def job_details(request):
    return render(request, "public/job_details.html")


def advanced_search(request):
    return render(request, "public/advanced_search.html")


def companies(request):
    return render(request, "public/companies.html")


def company_profile(request):
    return render(request, "public/company_profile.html")


def about(request):
    return render(request, "public/about.html")


def contact(request):
    return render(request, "public/contact.html")


def faq(request):
    return render(request, "public/faq.html")


def pricing(request):
    return render(request, "public/pricing.html")


def login(request):
    return render(request, "auth/login.html")


def register(request):
    return render(request, "auth/register.html")


def register_candidate(request):
    return render(request, "auth/register_candidate.html")


def register_employer(request):
    return render(request, "auth/register_employer.html")


def forgot_password(request):
    return render(request, "auth/forgot_password.html")


def reset_password(request):
    return render(request, "auth/reset_password.html")


@require_POST
def logout_view(request):
    """Log out Django session safely via POST with CSRF protection."""
    django_logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("ralthiring:login")


def _candidate_page(request, template, active_nav, dash_title, extra_ctx=None, dash_search="Search jobs..."):
    ctx = {
        "active_nav": active_nav,
        "dash_title": dash_title,
        "dash_search": dash_search,
    }
    if extra_ctx:
        ctx.update(extra_ctx)
    return render(request, template, ctx)


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_dashboard(request):
    profile = get_or_create_seeker_profile(request.user)
    return _candidate_page(
        request,
        "candidate/dashboard.html",
        "dashboard",
        "Candidate Dashboard",
        extra_ctx={"profile": profile},
    )


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_profile(request):
    """Render logged-in candidate's own dynamic profile with empty states and completion breakdown."""
    profile = get_or_create_seeker_profile(request.user)
    completion, _, missing_sections = profile.get_completion_details()
    if profile.profile_completion != completion:
        profile.recalculate_completion(save=True)

    resumes = list(profile.resumes.all())
    primary_resume = next((r for r in resumes if r.is_primary), resumes[0] if resumes else None)

    return _candidate_page(
        request,
        "candidate/profile.html",
        "profile",
        "My Profile",
        extra_ctx={
            "profile": profile,
            "skills": list(profile.skills.all()),
            "experiences": list(profile.experiences.all()),
            "educations": list(profile.educations.all()),
            "resumes": resumes,
            "primary_resume": primary_resume,
            "completion": completion,
            "missing_sections": missing_sections,
            "apps_count": Application.objects.filter(applicant=request.user).count(),
            "saved_count": SavedJob.objects.filter(user=request.user, job__is_deleted=False).count(),
            "unread_notifs_count": Notification.objects.filter(
                recipient=request.user, is_read=False
            ).count(),
        },
    )


@login_required(login_url="ralthiring:login")
@candidate_required
@transaction.atomic
def candidate_edit_profile(request):
    """Edit logged-in candidate's profile, photo, skills, education, and work experience."""
    profile = get_or_create_seeker_profile(request.user)
    if request.method == "POST":
        form = CandidateProfileEditForm(
            request.POST, request.FILES, instance=profile, user=request.user
        )
        if form.is_valid():
            user = request.user
            full_name = form.cleaned_data["full_name"]
            parts = full_name.split(" ", 1)
            user.full_name = full_name
            user.first_name = parts[0][:50]
            user.last_name = (parts[1] if len(parts) > 1 else "")[:50]
            user.mobile = form.cleaned_data["mobile"]
            user.phone = form.cleaned_data["mobile"]
            user.save(update_fields=["full_name", "first_name", "last_name", "mobile", "phone", "updated_at"])

            updated_profile = form.save(commit=False)
            updated_profile.location = updated_profile.current_city
            updated_profile.save()

            skills_list = form.cleaned_data.get("skills_input", [])
            sync_seeker_skills(profile=updated_profile, skill_names=skills_list)
            updated_profile.recalculate_completion(save=True)

            messages.success(request, "Your profile has been updated successfully.")
            return redirect("ralthiring:candidate_profile")
        messages.error(request, "Please fix the highlighted errors below.")
    else:
        form = CandidateProfileEditForm(instance=profile, user=request.user)

    return _candidate_page(
        request,
        "candidate/edit_profile.html",
        "edit-profile",
        "Edit Profile",
        extra_ctx={
            "profile": profile,
            "form": form,
            "edu_form": EducationForm(),
            "exp_form": WorkExperienceForm(),
            "skills": list(profile.skills.all()),
            "educations": list(profile.educations.all()),
            "experiences": list(profile.experiences.all()),
            "all_skill_names": list(Skill.objects.order_by("name").values_list("name", flat=True)[:100]),
        },
    )


@login_required(login_url="ralthiring:login")
@candidate_required
@require_POST
def candidate_education_save(request):
    """Create or update an education row owned by request.user's profile."""
    profile = get_or_create_seeker_profile(request.user)
    edu_id = (request.POST.get("edu_id") or "").strip()
    instance = None
    if edu_id.isdigit():
        instance = get_object_or_404(Education, pk=int(edu_id), profile=profile)

    form = EducationForm(request.POST, instance=instance)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.profile = profile
        obj.save()
        messages.success(request, "Education entry saved.")
    else:
        err_text = "; ".join(f"{k}: {', '.join(v)}" for k, v in form.errors.items())
        messages.error(request, f"Could not save education: {err_text}")
    return redirect("ralthiring:candidate_edit_profile")


@login_required(login_url="ralthiring:login")
@candidate_required
@require_POST
def candidate_education_delete(request, pk: int):
    """Delete an education entry belonging strictly to request.user's profile."""
    profile = get_or_create_seeker_profile(request.user)
    edu = get_object_or_404(Education, pk=pk, profile=profile)
    edu.delete()
    messages.success(request, "Education entry removed.")
    return redirect("ralthiring:candidate_edit_profile")


@login_required(login_url="ralthiring:login")
@candidate_required
@require_POST
def candidate_experience_save(request):
    """Create or update a work experience row owned by request.user's profile."""
    profile = get_or_create_seeker_profile(request.user)
    exp_id = (request.POST.get("exp_id") or "").strip()
    instance = None
    if exp_id.isdigit():
        instance = get_object_or_404(WorkExperience, pk=int(exp_id), profile=profile)

    form = WorkExperienceForm(request.POST, instance=instance)
    if form.is_valid():
        obj = form.save(commit=False)
        obj.profile = profile
        obj.save()
        messages.success(request, "Work experience saved.")
    else:
        err_text = "; ".join(f"{k}: {', '.join(v)}" for k, v in form.errors.items())
        messages.error(request, f"Could not save work experience: {err_text}")
    return redirect("ralthiring:candidate_edit_profile")


@login_required(login_url="ralthiring:login")
@candidate_required
@require_POST
def candidate_experience_delete(request, pk: int):
    """Delete a work experience entry belonging strictly to request.user's profile."""
    profile = get_or_create_seeker_profile(request.user)
    exp = get_object_or_404(WorkExperience, pk=pk, profile=profile)
    exp.delete()
    messages.success(request, "Work experience removed.")
    return redirect("ralthiring:candidate_edit_profile")


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_applications(request):
    apps = Application.objects.select_related("job", "job__company").filter(applicant=request.user)
    return _candidate_page(
        request,
        "candidate/applications.html",
        "applications",
        "My Applications",
        extra_ctx={"applications": apps},
    )


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_saved_jobs(request):
    saved = SavedJob.objects.select_related("job", "job__company").filter(
        user=request.user, job__is_deleted=False
    )
    return _candidate_page(
        request,
        "candidate/saved_jobs.html",
        "saved-jobs",
        "Saved Jobs",
        extra_ctx={"saved_jobs": saved},
    )


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_recommended_jobs(request):
    return _candidate_page(
        request,
        "candidate/recommended_jobs.html",
        "recommended-jobs",
        "Recommended Jobs",
    )


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_resume(request):
    profile = get_or_create_seeker_profile(request.user)
    if request.method == "POST":
        form = ResumeUploadForm(request.POST, request.FILES)
        if form.is_valid():
            upload_resume(
                profile=profile,
                uploaded_file=form.cleaned_data["file"],
                title=form.cleaned_data["title"],
                is_primary=form.cleaned_data.get("is_primary", True),
            )
            messages.success(request, "Resume uploaded successfully.")
            return redirect("ralthiring:candidate_resume")
        err_text = "; ".join(f"{k}: {', '.join(v)}" for k, v in form.errors.items())
        messages.error(request, f"Resume upload failed: {err_text}")
    else:
        form = ResumeUploadForm()

    return _candidate_page(
        request,
        "candidate/resume.html",
        "resume",
        "Resume Management",
        extra_ctx={"profile": profile, "resumes": list(profile.resumes.all()), "form": form},
    )


@login_required(login_url="ralthiring:login")
@candidate_required
@require_POST
def candidate_resume_primary(request, pk: int):
    profile = get_or_create_seeker_profile(request.user)
    set_primary_resume(profile=profile, resume_id=pk)
    messages.success(request, "Primary resume updated.")
    return redirect("ralthiring:candidate_resume")


@login_required(login_url="ralthiring:login")
@candidate_required
@require_POST
def candidate_resume_delete(request, pk: int):
    profile = get_or_create_seeker_profile(request.user)
    delete_resume(profile=profile, resume_id=pk)
    messages.success(request, "Resume deleted.")
    return redirect("ralthiring:candidate_resume")


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_notifications(request):
    notifs = Notification.objects.filter(recipient=request.user).order_by("-created_at")
    return _candidate_page(
        request,
        "candidate/notifications.html",
        "notifications",
        "Notifications",
        extra_ctx={"notifications_list": notifs},
    )


def _employer_page(request, template, active_nav, dash_title, dash_search="Search applicants..."):
    return render(
        request,
        template,
        {
            "active_nav": active_nav,
            "dash_title": dash_title,
            "dash_search": dash_search,
        },
    )


def employer_dashboard(request):
    return _employer_page(
        request, "employer/dashboard.html", "dashboard", "Employer Dashboard"
    )


def employer_company_profile(request):
    return _employer_page(
        request,
        "employer/company_profile.html",
        "company-profile",
        "Company Profile",
    )


def employer_post_job(request):
    return _employer_page(
        request, "employer/post_job.html", "post-job", "Post a New Job"
    )


def employer_manage_jobs(request):
    return _employer_page(
        request,
        "employer/manage_jobs.html",
        "manage-jobs",
        "Manage Posted Jobs",
    )


def employer_applicants(request):
    return _employer_page(
        request, "employer/applicants.html", "applicants", "Applicants"
    )


def employer_applicant_details(request):
    return _employer_page(
        request, "employer/applicant_details.html", "", "Dashboard"
    )


def employer_edit_job(request):
    return _employer_page(request, "employer/edit_job.html", "", "Dashboard")
