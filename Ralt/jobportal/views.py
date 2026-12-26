"""RaltHiring page views.

The RaltHiring templates are front-end demos, so these views simply render
the converted templates. Dashboard views also provide the sidebar/topbar
context used by the shared dashboard shells.
"""
from django.contrib import messages
from django.contrib.auth import logout as django_logout
from django.contrib.auth.decorators import login_required
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from core.decorators import candidate_required
from core.throttling import ResumeUploadRateThrottle
from jobs.models import Skill
from profiles.forms import (
    CandidateProfileEditForm,
    EducationForm,
    ResumeUploadForm,
    WorkExperienceForm,
)
from profiles.models import Resume
from profiles.services import (
    create_education,
    create_experience,
    delete_education,
    delete_experience,
    delete_resume,
    replace_resume,
    update_seeker_profile,
)
from profiles.selectors import get_or_create_seeker_profile


def home(request):
    return render(request, "public/home.html")


@require_POST
def logout_view(request):
    django_logout(request)
    messages.success(request, "You have been logged out.")
    return redirect("ralthiring:login")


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


def _candidate_page(request, template, active_nav, dash_title, dash_search="Search jobs..."):
    return render(
        request,
        template,
        {
            "active_nav": active_nav,
            "dash_title": dash_title,
            "dash_search": dash_search,
        },
    )


def candidate_dashboard(request):
    return _candidate_page(
        request, "candidate/dashboard.html", "dashboard", "Candidate Dashboard"
    )


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_profile(request):
    profile = get_or_create_seeker_profile(request.user)
    completion, _, missing_sections = profile.get_completion_details()
    return render(
        request,
        "candidate/profile.html",
        {
            "active_nav": "profile",
            "dash_title": "My Profile",
            "dash_search": "Search jobs...",
            "profile": profile,
            "completion": completion,
            "missing_sections": missing_sections,
            "skills": profile.skills.all(),
            "experiences": profile.experiences.all(),
            "educations": profile.educations.all(),
            "resume": Resume.objects.filter(profile=profile).first(),
        },
    )


def _candidate_edit_context(profile, form):
    return {
        "active_nav": "edit-profile",
        "dash_title": "Edit Profile",
        "dash_search": "Search jobs...",
        "profile": profile,
        "form": form,
        "experiences": profile.experiences.all(),
        "educations": profile.educations.all(),
        "all_skill_names": Skill.objects.order_by("name").values_list("name", flat=True),
    }


def _profile_form_error_message(form):
    return "; ".join(
        str(error)
        for field_errors in form.errors.values()
        for error in field_errors
    )


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_edit_profile(request):
    profile = get_or_create_seeker_profile(request.user)
    form = CandidateProfileEditForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        user=request.user,
        instance=profile,
    )
    if request.method == "POST" and form.is_valid():
        validated_data = dict(form.cleaned_data)
        name_parts = validated_data.pop("full_name").split(maxsplit=1)
        validated_data["first_name"] = name_parts[0]
        validated_data["last_name"] = name_parts[1] if len(name_parts) > 1 else ""
        validated_data["phone"] = validated_data.pop("mobile")
        validated_data["skill_names"] = validated_data.pop("skills_input")
        update_seeker_profile(user=request.user, validated_data=validated_data)
        messages.success(request, "Profile updated successfully.")
        return redirect("ralthiring:candidate_profile")

    return render(
        request,
        "candidate/edit_profile.html",
        _candidate_edit_context(profile, form),
    )


@require_POST
@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_experience_save(request):
    profile = get_or_create_seeker_profile(request.user)
    form = WorkExperienceForm(request.POST)
    if form.is_valid():
        create_experience(profile=profile, validated_data=form.cleaned_data)
        messages.success(request, "Work experience added.")
    else:
        messages.error(request, _profile_form_error_message(form))
    return redirect("ralthiring:candidate_edit_profile")


@require_POST
@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_experience_delete(request, experience_id):
    profile = get_or_create_seeker_profile(request.user)
    delete_experience(profile=profile, exp_id=experience_id)
    messages.success(request, "Work experience deleted.")
    return redirect("ralthiring:candidate_edit_profile")


@require_POST
@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_education_save(request):
    profile = get_or_create_seeker_profile(request.user)
    form = EducationForm(request.POST)
    if form.is_valid():
        create_education(profile=profile, validated_data=form.cleaned_data)
        messages.success(request, "Education added.")
    else:
        messages.error(request, _profile_form_error_message(form))
    return redirect("ralthiring:candidate_edit_profile")


@require_POST
@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_education_delete(request, education_id):
    profile = get_or_create_seeker_profile(request.user)
    delete_education(profile=profile, edu_id=education_id)
    messages.success(request, "Education deleted.")
    return redirect("ralthiring:candidate_edit_profile")


def candidate_applications(request):
    return _candidate_page(
        request, "candidate/applications.html", "applications", "My Applications"
    )


def candidate_saved_jobs(request):
    return _candidate_page(
        request, "candidate/saved_jobs.html", "saved-jobs", "Saved Jobs"
    )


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
    form = ResumeUploadForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
    )
    if request.method == "POST":
        throttle = ResumeUploadRateThrottle()
        if not throttle.allow_request(request, view=None):
            messages.error(request, "Upload rate limit exceeded. Please try again later.")
            return redirect("ralthiring:candidate_resume")

        if form.is_valid():
            resume = replace_resume(
                user=request.user,
                file=form.cleaned_data["file"],
                title=form.cleaned_data.get("title", ""),
            )
            if getattr(resume, "_replaced_previous", False):
                messages.success(
                    request, "Resume uploaded. Your previous resume was replaced."
                )
            else:
                messages.success(request, "Resume uploaded successfully.")
            return redirect("ralthiring:candidate_resume")

    return render(
        request,
        "candidate/resume.html",
        {
            "active_nav": "resume",
            "dash_title": "Resume Management",
            "dash_search": "Search jobs...",
            "form": form,
            "resume": Resume.objects.filter(profile=profile).first(),
        },
    )


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_resume_download(request):
    profile = get_or_create_seeker_profile(request.user)
    resume = get_object_or_404(Resume, profile=profile)
    if not resume.file:
        raise Http404("Resume file not found.")
    try:
        file_handle = resume.file.open("rb")
    except FileNotFoundError:
        raise Http404("Resume file not found.")
    return FileResponse(
        file_handle,
        as_attachment=True,
        filename=resume.original_filename,
        content_type=resume.mime_type,
    )


@require_POST
@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_resume_delete(request):
    profile = get_or_create_seeker_profile(request.user)
    if delete_resume(profile=profile):
        messages.success(request, "Resume deleted.")
    else:
        messages.info(request, "No resume was uploaded.")
    return redirect("ralthiring:candidate_resume")


def candidate_notifications(request):
    return _candidate_page(
        request, "candidate/notifications.html", "notifications", "Notifications"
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
