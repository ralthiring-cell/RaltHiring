"""RaltHiring page views (public pages, auth/OAuth pages, and dynamic candidate/employer portals)."""
import secrets
from urllib.parse import urlencode

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login as django_login, logout as django_logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import transaction
from django.db.models import Count, Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
import requests as http_requests
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied

from accounts.models import User
from accounts.services import authenticate_user, record_audit_log
from applications.models import Application
from applications.services import update_application_status
from companies.forms import CompanyProfileEditForm
from companies.models import Company, EmployerProfile
from companies.selectors import (
    get_employer_dashboard_stats,
    get_or_create_employer_profile,
)
from core.choices import (
    ApplicationStatus,
    ApprovalStatus,
    CompanyVerificationStatus,
    JobStatus,
    UserRole,
)
from core.decorators import candidate_required, employer_required
from core.exceptions import AccountLockedException, AppAPIException, EmailNotVerifiedException
from core.sanitization import sanitize_multiline_text, sanitize_plain_text
from core.utils import get_client_ip, unique_slugify
from core.validators import validate_indian_phone, validate_person_name
from jobs.forms import EmployerJobForm
from jobs.models import Job, SavedJob, Skill
from jobs.services import close_job, create_job, update_job
from notifications.models import Notification
from profiles.forms import (
    CandidateProfileEditForm,
    EducationForm,
    ResumeUploadForm,
    WorkExperienceForm,
)
from profiles.models import Education, JobSeekerProfile, Resume, WorkExperience
from profiles.selectors import get_or_create_seeker_profile
from profiles.services import (
    delete_resume,
    replace_resume,
    sync_seeker_skills,
)


def _redirect_for_role(user):
    if user.role == UserRole.EMPLOYER:
        return redirect("ralthiring:employer_dashboard")
    if user.role == UserRole.ADMIN or user.is_superuser:
        return redirect("/admin/")
    return redirect("ralthiring:candidate_dashboard")


def _oauth_flags() -> dict:
    return {
        "google_oauth_enabled": bool(
            getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
            and getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "")
        ),
        "linkedin_oauth_enabled": bool(
            getattr(settings, "LINKEDIN_OAUTH_CLIENT_ID", "")
            and getattr(settings, "LINKEDIN_OAUTH_CLIENT_SECRET", "")
        ),
    }


def _start_browser_session(request, user, remember_me: bool = False) -> None:
    """Clear stale flash messages and log user into Django session."""
    list(messages.get_messages(request))
    django_login(request, user, backend="django.contrib.auth.backends.ModelBackend")
    request.session.set_expiry(30 * 86400 if remember_me else 0)


def home(request):
    return render(request, "public/home.html")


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
    """Render login page and handle standard CSRF form POST fallback alongside JWT login."""
    ctx = _oauth_flags()
    ctx["selected_role"] = "candidate"

    if request.method == "POST":
        identifier = (request.POST.get("identifier") or "").strip()
        password = request.POST.get("password") or ""
        remember_me = bool(request.POST.get("remember_me"))
        tab_role = (request.POST.get("role") or "candidate").strip().lower()
        ctx["selected_role"] = "employer" if tab_role == "employer" else "candidate"
        expected_role = (
            UserRole.EMPLOYER if tab_role == "employer" else UserRole.JOB_SEEKER
        )

        # Basic IP rate limit (5 requests/min) matching DRF LoginRateThrottle
        ip = get_client_ip(request) or "unknown"
        rl_key = f"ssr_login_rl:{ip}"
        attempts = cache.get(rl_key, 0)
        if attempts >= 5:
            ctx["login_error"] = "Too many login attempts. Please wait a minute and try again."
            return render(request, "auth/login.html", ctx, status=429)
        cache.set(rl_key, attempts + 1, timeout=60)

        try:
            user, _ = authenticate_user(
                identifier=identifier,
                password=password,
                remember_me=remember_me,
                expected_role=expected_role,
                request=request,
            )
        except AccountLockedException as exc:
            ctx["login_error"] = str(exc.detail)
            return render(request, "auth/login.html", ctx, status=423)
        except (AuthenticationFailed, PermissionDenied, EmailNotVerifiedException) as exc:
            ctx["login_error"] = str(exc.detail)
            return render(request, "auth/login.html", ctx, status=401)

        _start_browser_session(request, user, remember_me=remember_me)
        return _redirect_for_role(user)

    return render(request, "auth/login.html", ctx)


def oauth_google_start(request):
    client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
    client_secret = getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        messages.info(request, "Google sign-in is coming soon.")
        return redirect("ralthiring:login")

    state = secrets.token_urlsafe(24)
    request.session["oauth_state"] = state
    request.session["oauth_provider"] = "google"
    redirect_uri = request.build_absolute_uri(reverse("ralthiring:oauth_google_callback"))
    params = urlencode(
        {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "prompt": "select_account",
        }
    )
    return redirect(f"https://accounts.google.com/o/oauth2/v2/auth?{params}")


def oauth_google_callback(request):
    client_id = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
    client_secret = getattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        messages.info(request, "Google sign-in is coming soon.")
        return redirect("ralthiring:login")

    state = request.GET.get("state", "")
    code = request.GET.get("code", "")
    if not code or state != request.session.pop("oauth_state", None):
        messages.error(request, "Google authentication failed or expired.")
        return redirect("ralthiring:login")

    redirect_uri = request.build_absolute_uri(reverse("ralthiring:oauth_google_callback"))
    token_resp = http_requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=10,
    )
    if not token_resp.ok:
        messages.error(request, "Unable to complete Google sign-in.")
        return redirect("ralthiring:login")

    token_json = token_resp.json()
    raw_id_token = token_json.get("id_token", "")
    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token as google_id_token

        id_info = google_id_token.verify_oauth2_token(
            raw_id_token, google_requests.Request(), client_id
        )
    except Exception:
        messages.error(request, "Invalid Google authentication response.")
        return redirect("ralthiring:login")

    email = (id_info.get("email") or "").strip().lower()
    if not email or not id_info.get("email_verified"):
        messages.error(request, "Google account email is not verified.")
        return redirect("ralthiring:login")

    full_name = (id_info.get("name") or email.split("@", 1)[0])[:50]
    sub = id_info.get("sub", "")
    return _finish_social_callback(
        request, provider="google", sub=sub, email=email, full_name=full_name
    )


def oauth_linkedin_start(request):
    client_id = getattr(settings, "LINKEDIN_OAUTH_CLIENT_ID", "")
    client_secret = getattr(settings, "LINKEDIN_OAUTH_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        messages.info(request, "LinkedIn sign-in is coming soon.")
        return redirect("ralthiring:login")

    state = secrets.token_urlsafe(24)
    request.session["oauth_state"] = state
    request.session["oauth_provider"] = "linkedin"
    redirect_uri = request.build_absolute_uri(reverse("ralthiring:oauth_linkedin_callback"))
    params = urlencode(
        {
            "response_type": "code",
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "state": state,
            "scope": "openid profile email",
        }
    )
    return redirect(f"https://www.linkedin.com/oauth/v2/authorization?{params}")


def oauth_linkedin_callback(request):
    client_id = getattr(settings, "LINKEDIN_OAUTH_CLIENT_ID", "")
    client_secret = getattr(settings, "LINKEDIN_OAUTH_CLIENT_SECRET", "")
    if not client_id or not client_secret:
        messages.info(request, "LinkedIn sign-in is coming soon.")
        return redirect("ralthiring:login")

    state = request.GET.get("state", "")
    code = request.GET.get("code", "")
    if not code or state != request.session.pop("oauth_state", None):
        messages.error(request, "LinkedIn authentication failed or expired.")
        return redirect("ralthiring:login")

    redirect_uri = request.build_absolute_uri(reverse("ralthiring:oauth_linkedin_callback"))
    token_resp = http_requests.post(
        "https://www.linkedin.com/oauth/v2/accessToken",
        data={
            "grant_type": "authorization_code",
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
        },
        timeout=10,
    )
    if not token_resp.ok:
        messages.error(request, "Unable to complete LinkedIn sign-in.")
        return redirect("ralthiring:login")

    access_token = token_resp.json().get("access_token", "")
    info_resp = http_requests.get(
        "https://api.linkedin.com/v2/userinfo",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=10,
    )
    if not info_resp.ok:
        messages.error(request, "Could not fetch LinkedIn profile details.")
        return redirect("ralthiring:login")

    info = info_resp.json()
    email = (info.get("email") or "").strip().lower()
    if not email:
        messages.error(request, "LinkedIn account did not provide a verified email.")
        return redirect("ralthiring:login")

    full_name = (info.get("name") or email.split("@", 1)[0])[:50]
    sub = info.get("sub", "")
    return _finish_social_callback(
        request, provider="linkedin", sub=sub, email=email, full_name=full_name
    )


def _finish_social_callback(request, *, provider: str, sub: str, email: str, full_name: str):
    existing = User.objects.filter(email__iexact=email).first()
    if existing is not None:
        if not existing.is_active:
            messages.error(request, "This account has been deactivated.")
            return redirect("ralthiring:login")
        if provider == "google" and sub and not existing.google_sub:
            existing.google_sub = sub
            existing.save(update_fields=["google_sub", "updated_at"])
        elif provider == "linkedin" and sub and not existing.linkedin_sub:
            existing.linkedin_sub = sub
            existing.save(update_fields=["linkedin_sub", "updated_at"])
        _start_browser_session(request, existing, remember_me=True)
        record_audit_log(
            action=f"{provider.upper()}_LOGIN_SUCCESS",
            actor=existing,
            target_type="User",
            target_id=existing.id,
            request=request,
        )
        return _redirect_for_role(existing)

    request.session["pending_social_auth"] = {
        "provider": provider,
        "sub": sub,
        "email": email,
        "full_name": full_name,
    }
    return redirect("ralthiring:social_complete")


@transaction.atomic
def social_complete_signup(request):
    """Collect role, mobile number (and company/designation for employers) on first social login."""
    pending = request.session.get("pending_social_auth")
    if not pending:
        return redirect("ralthiring:login")

    errors = {}
    if request.method == "POST":
        role = (request.POST.get("role") or UserRole.JOB_SEEKER).strip()
        mobile_raw = (request.POST.get("mobile") or "").strip()
        company_name = sanitize_plain_text(request.POST.get("company_name") or "")
        designation = sanitize_plain_text(request.POST.get("designation") or "")
        full_name_raw = sanitize_plain_text(
            request.POST.get("full_name") or pending.get("full_name") or ""
        )

        try:
            full_name = validate_person_name(full_name_raw, field_label="Full name")
        except Exception as exc:
            errors["full_name"] = str(getattr(exc, "detail", exc))

        try:
            mobile = validate_indian_phone(mobile_raw)
            if User.all_objects.filter(Q(mobile=mobile) | Q(phone=mobile)).exists():
                errors["mobile"] = "This mobile number is already registered."
        except Exception as exc:
            mobile = ""
            errors["mobile"] = str(getattr(exc, "detail", exc))

        if role not in (UserRole.JOB_SEEKER, UserRole.EMPLOYER):
            errors["role"] = "Please select Candidate or Employer."

        if role == UserRole.EMPLOYER:
            if len(company_name) < 2 or len(company_name) > 100:
                errors["company_name"] = "Company name must be 2 to 100 characters."
            if len(designation) < 2 or len(designation) > 100:
                errors["designation"] = "Designation must be 2 to 100 characters."

        if not errors:
            parts = full_name.split(" ", 1)
            provider = pending["provider"]
            sub = pending.get("sub", "")
            user = User.objects.create_user(
                email=pending["email"],
                password=None,
                full_name=full_name[:50],
                first_name=parts[0][:50],
                last_name=(parts[1] if len(parts) > 1 else "")[:50],
                mobile=mobile,
                phone=mobile,
                role=role,
                is_email_verified=True,
                auth_provider=provider,
                google_sub=sub if provider == "google" else "",
                linkedin_sub=sub if provider == "linkedin" else "",
                _skip_employer_signal=(role == UserRole.EMPLOYER),
            )
            if role == UserRole.EMPLOYER:
                existing_comp = Company.objects.filter(name__iexact=company_name).first()
                if existing_comp is None:
                    existing_comp = Company.objects.create(
                        name=company_name,
                        slug=unique_slugify(Company, company_name, max_length=190),
                        approval_status=ApprovalStatus.APPROVED,
                        is_verified=False,
                        verification_status=CompanyVerificationStatus.PENDING,
                    )
                EmployerProfile.objects.create(
                    user=user,
                    company=existing_comp,
                    designation=designation,
                    is_primary_contact=not existing_comp.employers.exists(),
                )
                existing_comp.recalculate_completion(save=True)
            else:
                profile, _ = JobSeekerProfile.objects.get_or_create(user=user)
                profile.recalculate_completion(save=True)

            request.session.pop("pending_social_auth", None)
            _start_browser_session(request, user, remember_me=True)
            return _redirect_for_role(user)

    return render(
        request,
        "auth/social_complete.html",
        {"pending": pending, "errors": errors},
    )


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

    resume = Resume.objects.filter(profile=profile).first()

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
            "resume": resume,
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
    """Single-resume management page with strict validation, rate limit, and atomic replace."""
    profile = get_or_create_seeker_profile(request.user)
    resume = Resume.objects.filter(profile=profile).first()

    if request.method == "POST":
        rl_key = f"ssr_resume_upload_rl:{request.user.id}"
        uploads_count = cache.get(rl_key, 0)
        if uploads_count >= 10:
            messages.error(request, "Upload rate limit exceeded. Please try again later.")
            return _candidate_page(
                request,
                "candidate/resume.html",
                "resume",
                "Resume Management",
                extra_ctx={"profile": profile, "resume": resume, "form": ResumeUploadForm()},
            )

        form = ResumeUploadForm(request.POST, request.FILES)
        if form.is_valid():
            cache.set(rl_key, uploads_count + 1, timeout=3600)
            new_resume = replace_resume(
                user=request.user,
                file=form.cleaned_data["file"],
                title=form.cleaned_data.get("title", ""),
            )
            if getattr(new_resume, "_replaced_previous", False):
                messages.success(
                    request, "Resume uploaded. Your previous resume was replaced."
                )
            else:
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
        extra_ctx={"profile": profile, "resume": resume, "form": form},
    )


@login_required(login_url="ralthiring:login")
@candidate_required
def candidate_resume_download(request):
    """Download the logged-in candidate's own resume securely."""
    profile = get_or_create_seeker_profile(request.user)
    resume = get_object_or_404(Resume, profile=profile)
    if not resume.file:
        raise Http404("Resume file not found.")
    try:
        fh = resume.file.open("rb")
    except FileNotFoundError:
        raise Http404("Resume file not found.")
    return FileResponse(
        fh,
        as_attachment=True,
        filename=resume.original_filename,
        content_type=resume.mime_type,
    )


@login_required(login_url="ralthiring:login")
@candidate_required
@require_POST
def candidate_resume_delete(request, pk: int | None = None):
    """Delete the logged-in candidate's resume row and physical file."""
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


def _employer_page(
    request, template, active_nav, dash_title, extra_ctx=None, dash_search="Search applicants..."
):
    ctx = {
        "active_nav": active_nav,
        "dash_title": dash_title,
        "dash_search": dash_search,
    }
    if extra_ctx:
        ctx.update(extra_ctx)
    return render(request, template, ctx)


def _format_job_delta(this_month: int, last_month: int, total: int) -> str:
    if total == 0:
        return ""
    if last_month == 0:
        return f"+{this_month} this month" if this_month > 0 else ""
    diff = this_month - last_month
    sign = "+" if diff >= 0 else ""
    return f"{sign}{diff} vs last month"


def _format_app_delta(this_month: int, last_month: int, total: int) -> str:
    if total == 0:
        return ""
    if last_month == 0:
        return f"+{this_month} this month" if this_month > 0 else ""
    pct = round(((this_month - last_month) / last_month) * 100)
    sign = "+" if pct >= 0 else ""
    return f"{sign}{pct}% vs last month"


@login_required(login_url="ralthiring:login")
@employer_required
def employer_dashboard(request):
    """Dynamic employer dashboard scoped strictly to the logged-in employer's company."""
    emp_profile = get_or_create_employer_profile(request.user)
    company = emp_profile.company
    completion, _, missing_items = company.get_completion_details()
    if company.profile_completion != completion:
        company.recalculate_completion(save=True)

    stats = get_employer_dashboard_stats(company=company)

    # Chart 1: Applicants per Job
    job_chart_rows = list(
        Job.objects.filter(company=company)
        .annotate(real_app_count=Count("applications", filter=Q(applications__is_deleted=False)))
        .order_by("-real_app_count", "-posted_at")[:8]
    )
    bar_chart_data = {
        "labels": [j.title for j in job_chart_rows],
        "counts": [j.real_app_count for j in job_chart_rows],
    }

    # Chart 2: Hiring Funnel (Applied, Shortlisted, Interview, Hired, Rejected)
    funnel = stats["funnel_counts"]
    funnel_chart_data = {
        "labels": ["Applied", "Shortlisted", "Interview", "Hired", "Rejected"],
        "counts": [
            funnel["applied"],
            funnel["shortlisted"],
            funnel["interview"],
            funnel["hired"],
            funnel["rejected"],
        ],
    }

    recent_applicants = list(
        Application.objects.select_related("applicant", "applicant__seeker_profile", "job")
        .filter(job__company=company)
        .order_by("-applied_at")[:5]
    )
    recent_jobs = list(
        Job.objects.filter(company=company)
        .annotate(real_app_count=Count("applications", filter=Q(applications__is_deleted=False)))
        .order_by("-posted_at")[:5]
    )

    return _employer_page(
        request,
        "employer/dashboard.html",
        "dashboard",
        "Employer Dashboard",
        extra_ctx={
            "company": company,
            "emp_profile": emp_profile,
            "stats": stats,
            "jobs_delta_text": _format_job_delta(
                stats["jobs_this_month"], stats["jobs_last_month"], stats["total_jobs"]
            ),
            "apps_delta_text": _format_app_delta(
                stats["apps_this_month"], stats["apps_last_month"], stats["total_applications"]
            ),
            "bar_chart_data": bar_chart_data,
            "funnel_chart_data": funnel_chart_data,
            "has_bar_data": len(bar_chart_data["labels"]) > 0,
            "has_funnel_data": stats["total_applications"] > 0,
            "recent_applicants": recent_applicants,
            "recent_jobs": recent_jobs,
            "completion": completion,
            "missing_items": missing_items,
            "now": timezone.now(),
        },
    )


@login_required(login_url="ralthiring:login")
@employer_required
def employer_company_profile(request):
    """Display logged-in employer's real Company Profile with completion checklist and empty states."""
    emp_profile = get_or_create_employer_profile(request.user)
    company = emp_profile.company
    completion, status_map, missing_items = company.get_completion_details()
    if company.profile_completion != completion:
        company.recalculate_completion(save=True)

    jobs_used = Job.objects.filter(company=company).count()
    return _employer_page(
        request,
        "employer/company_profile.html",
        "company-profile",
        "Company Profile",
        extra_ctx={
            "company": company,
            "emp_profile": emp_profile,
            "completion": completion,
            "status_map": status_map,
            "missing_items": missing_items,
            "jobs_used": jobs_used,
        },
    )


@login_required(login_url="ralthiring:login")
@employer_required
@transaction.atomic
def employer_company_edit(request):
    """Edit logged-in employer's own Company Profile with strict validation and completion recalculation."""
    emp_profile = get_or_create_employer_profile(request.user)
    company = emp_profile.company

    if request.method == "POST":
        form = CompanyProfileEditForm(
            request.POST, request.FILES, instance=company, employer_profile=emp_profile
        )
        if form.is_valid():
            updated_company = form.save(commit=False)
            updated_company.description = updated_company.about
            updated_company.save()

            new_designation = form.cleaned_data.get("designation", "")
            if new_designation != emp_profile.designation:
                emp_profile.designation = new_designation
                emp_profile.save(update_fields=["designation", "updated_at"])

            updated_company.recalculate_completion(save=True)
            record_audit_log(
                action="COMPANY_UPDATED",
                actor=request.user,
                target_type="Company",
                target_id=updated_company.id,
                request=request,
            )
            messages.success(request, "Company profile updated successfully.")
            if form.domain_warning:
                messages.warning(request, form.domain_warning)
            return redirect("ralthiring:employer_company_profile")
        messages.error(request, "Please fix the highlighted errors below.")
    else:
        form = CompanyProfileEditForm(instance=company, employer_profile=emp_profile)

    completion, _, missing_items = company.get_completion_details()
    return _employer_page(
        request,
        "employer/company_edit.html",
        "company-profile",
        "Edit Company Profile",
        extra_ctx={
            "company": company,
            "emp_profile": emp_profile,
            "form": form,
            "completion": completion,
            "missing_items": missing_items,
        },
    )


@login_required(login_url="ralthiring:login")
@employer_required
def employer_post_job(request):
    """Create a new job posting for the employer's company, enforcing plan job_limit."""
    emp_profile = get_or_create_employer_profile(request.user)
    company = emp_profile.company
    jobs_used = Job.objects.filter(company=company).count()
    plan_limit_reached = jobs_used >= company.job_limit

    if request.method == "POST":
        if plan_limit_reached:
            messages.error(
                request,
                f"You have reached your {company.plan_name} plan limit ({company.job_limit} jobs). Upgrade your plan to post more jobs.",
            )
            form = EmployerJobForm(request.POST)
        elif company.approval_status == ApprovalStatus.BANNED:
            messages.error(request, "Your company account is suspended from posting jobs.")
            form = EmployerJobForm(request.POST)
        else:
            form = EmployerJobForm(request.POST)
            if form.is_valid():
                is_draft = request.POST.get("submit_action") == "draft"
                cd = form.cleaned_data
                try:
                    job = create_job(
                        employer_user=request.user,
                        validated_data={
                            "title": cd["title"],
                            "category": cd["category"],
                            "department": cd.get("department", ""),
                            "job_type": cd["job_type"],
                            "work_mode": cd["work_mode"],
                            "openings": cd["openings"],
                            "location": cd["location"],
                            "experience_min": cd["experience_min"],
                            "experience_max": cd["experience_max"],
                            "salary_min": cd["salary_min"],
                            "salary_max": cd["salary_max"],
                            "currency": cd["currency"],
                            "education_requirement": cd.get("education_requirement", ""),
                            "description": cd["description"],
                            "responsibilities": cd.get("responsibilities", ""),
                            "qualifications": cd.get("qualifications", ""),
                            "is_featured": cd.get("is_featured", False),
                            "expires_at": cd["expires_date"],
                            "skills": cd["skills_input"],
                            "status": JobStatus.DRAFT if is_draft else JobStatus.ACTIVE,
                        },
                        request=request,
                    )
                except AppAPIException as exc:
                    messages.error(request, str(exc.detail))
                else:
                    if job.status == JobStatus.DRAFT:
                        messages.success(request, "Job saved as draft.")
                    elif job.status == JobStatus.PENDING_REVIEW:
                        messages.info(
                            request,
                            "Job submitted and is pending admin review because your company is not verified yet.",
                        )
                    else:
                        messages.success(request, "Job published successfully.")
                    return redirect("ralthiring:employer_manage_jobs")
            else:
                messages.error(request, "Please fix the highlighted errors below.")
    else:
        form = EmployerJobForm()

    return _employer_page(
        request,
        "employer/post_job.html",
        "post-job",
        "Post a New Job",
        extra_ctx={
            "company": company,
            "form": form,
            "jobs_used": jobs_used,
            "plan_limit_reached": plan_limit_reached,
        },
    )


@login_required(login_url="ralthiring:login")
@employer_required
def employer_manage_jobs(request):
    """List and manage only the logged-in employer's company jobs."""
    emp_profile = get_or_create_employer_profile(request.user)
    company = emp_profile.company

    if request.method == "POST":
        action = (request.POST.get("action") or "").strip()
        job_id = (request.POST.get("job_id") or "").strip()
        if job_id.isdigit():
            job = get_object_or_404(Job, pk=int(job_id), company=company)
            if action == "close":
                close_job(job=job, actor=request.user, request=request)
                messages.success(request, f"Closed '{job.title}'.")
            elif action == "reopen":
                if company.is_verified:
                    job.status = JobStatus.ACTIVE
                    job.is_approved = True
                else:
                    job.status = JobStatus.PENDING_REVIEW
                    job.is_approved = False
                job.save(update_fields=["status", "is_approved", "updated_at"])
                messages.success(request, f"Updated '{job.title}'.")
            elif action == "delete":
                job.soft_delete()
                messages.success(request, f"Deleted '{job.title}'.")
        return redirect("ralthiring:employer_manage_jobs")

    status_filter = (request.GET.get("status") or "all").strip().lower()
    search = (request.GET.get("q") or "").strip()
    now = timezone.now()

    qs = (
        Job.objects.filter(company=company)
        .annotate(real_app_count=Count("applications", filter=Q(applications__is_deleted=False)))
        .order_by("-posted_at")
    )
    if status_filter == "active":
        qs = qs.filter(status=JobStatus.ACTIVE, expires_at__gt=now)
    elif status_filter == "pending_review":
        qs = qs.filter(status=JobStatus.PENDING_REVIEW)
    elif status_filter == "draft":
        qs = qs.filter(status=JobStatus.DRAFT)
    elif status_filter == "closed":
        qs = qs.filter(status=JobStatus.CLOSED)
    elif status_filter == "expired":
        qs = qs.filter(Q(status=JobStatus.EXPIRED) | Q(status=JobStatus.ACTIVE, expires_at__lte=now))

    if search:
        qs = qs.filter(Q(title__icontains=search) | Q(location__icontains=search))

    return _employer_page(
        request,
        "employer/manage_jobs.html",
        "manage-jobs",
        "Manage Posted Jobs",
        extra_ctx={
            "company": company,
            "jobs_list": list(qs),
            "status_filter": status_filter,
            "search_query": search,
            "now": now,
        },
        dash_search="Search jobs...",
    )


@login_required(login_url="ralthiring:login")
@employer_required
def employer_edit_job(request, pk: int | None = None):
    """Edit an existing job owned strictly by the logged-in employer's company."""
    emp_profile = get_or_create_employer_profile(request.user)
    company = emp_profile.company
    job_id = pk or request.GET.get("id") or request.POST.get("job_id")
    if not job_id or not str(job_id).isdigit():
        return redirect("ralthiring:employer_manage_jobs")

    job = get_object_or_404(Job, pk=int(job_id), company=company)
    if request.method == "POST":
        form = EmployerJobForm(request.POST, instance=job)
        if form.is_valid():
            cd = form.cleaned_data
            is_draft = request.POST.get("submit_action") == "draft"
            new_status = job.status
            if is_draft:
                new_status = JobStatus.DRAFT
            elif job.status == JobStatus.DRAFT:
                new_status = JobStatus.ACTIVE if company.is_verified else JobStatus.PENDING_REVIEW

            update_job(
                job=job,
                validated_data={
                    "title": cd["title"],
                    "category": cd["category"],
                    "department": cd.get("department", ""),
                    "job_type": cd["job_type"],
                    "work_mode": cd["work_mode"],
                    "openings": cd["openings"],
                    "location": cd["location"],
                    "experience_min": cd["experience_min"],
                    "experience_max": cd["experience_max"],
                    "salary_min": cd["salary_min"],
                    "salary_max": cd["salary_max"],
                    "currency": cd["currency"],
                    "education_requirement": cd.get("education_requirement", ""),
                    "description": cd["description"],
                    "responsibilities": cd.get("responsibilities", ""),
                    "qualifications": cd.get("qualifications", ""),
                    "is_featured": cd.get("is_featured", False),
                    "expires_at": cd["expires_date"],
                    "skills": cd["skills_input"],
                    "status": new_status,
                },
                actor=request.user,
                request=request,
            )
            messages.success(request, "Job updated successfully.")
            return redirect("ralthiring:employer_manage_jobs")
        messages.error(request, "Please fix the highlighted errors below.")
    else:
        form = EmployerJobForm(instance=job)

    return _employer_page(
        request,
        "employer/edit_job.html",
        "manage-jobs",
        "Edit Job",
        extra_ctx={"company": company, "job": job, "form": form},
    )


@login_required(login_url="ralthiring:login")
@employer_required
def employer_applicants(request):
    """List and update applicants strictly belonging to the logged-in employer's company."""
    emp_profile = get_or_create_employer_profile(request.user)
    company = emp_profile.company

    if request.method == "POST":
        new_status = (request.POST.get("status") or "").strip().lower()
        single_id = (request.POST.get("application_id") or "").strip()
        bulk_ids = request.POST.getlist("application_ids")
        target_ids = [int(single_id)] if single_id.isdigit() else [
            int(i) for i in bulk_ids if str(i).isdigit()
        ]
        valid_statuses = {
            ApplicationStatus.SHORTLISTED,
            ApplicationStatus.INTERVIEW,
            ApplicationStatus.HIRED,
            ApplicationStatus.REJECTED,
        }
        if target_ids and new_status in valid_statuses:
            apps_to_update = Application.objects.select_related("job", "job__company", "applicant").filter(
                pk__in=target_ids, job__company=company
            )
            updated_count = 0
            for app in apps_to_update:
                try:
                    update_application_status(
                        application=app,
                        employer_user=request.user,
                        new_status=new_status,
                        request=request,
                    )
                    updated_count += 1
                except AppAPIException:
                    continue
            if updated_count:
                messages.success(
                    request,
                    f"Updated {updated_count} application(s) to {new_status.title()}.",
                )
        return redirect("ralthiring:employer_applicants")

    job_filter = (request.GET.get("job") or "").strip()
    status_filter = (request.GET.get("status") or "").strip().lower()
    search = (request.GET.get("q") or "").strip()

    qs = (
        Application.objects.select_related(
            "applicant", "applicant__seeker_profile", "job"
        )
        .filter(job__company=company)
        .order_by("-applied_at")
    )
    if job_filter.isdigit():
        qs = qs.filter(job_id=int(job_filter))
    if status_filter:
        qs = qs.filter(status=status_filter)
    if search:
        qs = qs.filter(
            Q(applicant__full_name__icontains=search)
            | Q(applicant__email__icontains=search)
            | Q(job__title__icontains=search)
            | Q(applicant__seeker_profile__skills__name__icontains=search)
        ).distinct()

    company_jobs = list(Job.objects.filter(company=company).order_by("-posted_at"))
    return _employer_page(
        request,
        "employer/applicants.html",
        "applicants",
        "Applicants",
        extra_ctx={
            "company": company,
            "applicants": list(qs),
            "company_jobs": company_jobs,
            "job_filter": job_filter,
            "status_filter": status_filter,
            "search_query": search,
        },
    )


@login_required(login_url="ralthiring:login")
@employer_required
def employer_applicant_details(request, pk: int | None = None):
    """View a single applicant's profile/resume and update status strictly within company ownership."""
    emp_profile = get_or_create_employer_profile(request.user)
    company = emp_profile.company
    app_id = pk or request.GET.get("id") or request.POST.get("application_id")
    if not app_id or not str(app_id).isdigit():
        return redirect("ralthiring:employer_applicants")

    application = get_object_or_404(
        Application.objects.select_related(
            "applicant", "applicant__seeker_profile", "job", "job__company"
        ),
        pk=int(app_id),
        job__company=company,
    )

    if application.viewed_at is None:
        application.viewed_at = timezone.now()
        application.save(update_fields=["viewed_at", "updated_at"])

    if request.method == "POST":
        action = (request.POST.get("action") or "status").strip()
        if action == "note":
            notes = sanitize_multiline_text(request.POST.get("employer_notes") or "")[:4000]
            application.employer_notes = notes
            application.save(update_fields=["employer_notes", "updated_at"])
            messages.success(request, "Recruiter note saved.")
        else:
            new_status = (request.POST.get("status") or "").strip().lower()
            note = sanitize_multiline_text(request.POST.get("note") or "")[:1000]
            valid_statuses = {
                ApplicationStatus.APPLIED,
                ApplicationStatus.SHORTLISTED,
                ApplicationStatus.INTERVIEW,
                ApplicationStatus.HIRED,
                ApplicationStatus.REJECTED,
            }
            if new_status in valid_statuses:
                try:
                    update_application_status(
                        application=application,
                        employer_user=request.user,
                        new_status=new_status,
                        note=note,
                        request=request,
                    )
                    messages.success(request, f"Application status updated to {new_status.title()}.")
                except AppAPIException as exc:
                    messages.error(request, str(exc.detail))
        return redirect("ralthiring:employer_applicant_details_pk", pk=application.id)

    seeker_profile = getattr(application.applicant, "seeker_profile", None)
    skills = list(seeker_profile.skills.all()) if seeker_profile else []
    experiences = list(seeker_profile.experiences.all()) if seeker_profile else []
    educations = list(seeker_profile.educations.all()) if seeker_profile else []
    history = list(application.status_history.select_related("changed_by").all())
    other_applicants = list(
        Application.objects.select_related("applicant", "job")
        .filter(job__company=company)
        .exclude(pk=application.pk)
        .order_by("-applied_at")[:5]
    )

    return _employer_page(
        request,
        "employer/applicant_details.html",
        "applicants",
        "Applicant Details",
        extra_ctx={
            "company": company,
            "application": application,
            "seeker_profile": seeker_profile,
            "skills": skills,
            "experiences": experiences,
            "educations": educations,
            "status_history": history,
            "other_applicants": other_applicants,
        },
    )


@login_required(login_url="ralthiring:login")
@employer_required
def employer_applicant_resume_download(request, pk: int):
    """Download the immutable resume snapshot attached to an application owned by the employer's company."""
    emp_profile = get_or_create_employer_profile(request.user)
    application = get_object_or_404(
        Application.objects.select_related("job"),
        pk=pk,
        job__company=emp_profile.company,
    )
    if not application.resume_snapshot:
        raise Http404("No resume attached.")
    try:
        fh = application.resume_snapshot.open("rb")
    except FileNotFoundError:
        raise Http404("Resume snapshot file not found.")
    return FileResponse(
        fh,
        as_attachment=True,
        filename=application.resume_original_filename or "resume.pdf",
        content_type=application.resume_mime_type or "application/pdf",
    )
