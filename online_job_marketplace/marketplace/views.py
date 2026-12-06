import re
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import User
from django.db import IntegrityError
from django.http import JsonResponse, HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST, require_GET
from .forms import RequisitionForm, JobPostingForm, ApplicationForm, ProfileForm
from .models import (UserProfile, Requisition, JobPosting, Referral, Application,
                     StageTransitionLog, ComplianceRuleCheck, FraudFlag, AuditLog)

def role(user):
    return getattr(getattr(user, "profile", None), "role", "")

def has_role(user, *roles):
    return user.is_authenticated and (user.is_superuser or role(user) in roles)

def require_role(user, *roles):
    return has_role(user, *roles)

def audit(actor, action, obj=None, detail=""):
    AuditLog.objects.create(actor=actor if getattr(actor, "is_authenticated", False) else None,
        action=action, object_type=obj.__class__.__name__ if obj else "System",
        object_id=obj.pk if obj else None, detail=detail)

def policy_job(job, actor=None):
    checks = []
    checks.append(("salary_transparency", bool(job.salary_min and job.salary_max and job.salary_min <= job.salary_max),
                   "A valid salary range is mandatory."))
    risky = re.search(r"\b(young man|native speaker only|married|unmarried|no women|male only|female only)\b",
                      job.description + " " + job.title, re.I)
    checks.append(("equal_opportunity_language", not bool(risky),
                   "Potential discriminatory language detected." if risky else "No prohibited phrase matched."))
    for name, passed, detail in checks:
        ComplianceRuleCheck.objects.create(subject_type="job", subject_id=job.pk, rule=name,
            passed=passed, detail=detail, reviewed_by=actor)
    return all(x[1] for x in checks), checks

def fraud_scan(job):
    flags = []
    text = (job.description + " " + job.title).lower()
    if job.external_url and any(x in job.external_url.lower() for x in ["bit.ly", "tinyurl", "grabify", "credential"]):
        flags.append(("Suspicious external link / possible credential harvesting", 90))
    if not job.employer.profile.verified_domain:
        flags.append(("Employer domain is not verified", 35))
    if JobPosting.objects.filter(employer=job.employer, title__iexact=job.title).exclude(pk=job.pk).exists():
        flags.append(("Potential duplicate / ghost job posting", 55))
    if any(x in text for x in ["pay to apply", "send password", "bank login", "guaranteed job"]):
        flags.append(("High-risk scam language detected", 95))
    for reason, score in flags:
        FraudFlag.objects.create(job=job, reason=reason, score=score)
    return flags

def job_board(request):
    jobs = JobPosting.objects.filter(status=JobPosting.Status.LIVE).select_related("employer")
    return render(request, "job_board.html", {"jobs": jobs})

@require_GET
def job_search(request):
    qs = JobPosting.objects.filter(status=JobPosting.Status.LIVE)
    q = request.GET.get("q", "").strip()
    location = request.GET.get("location", "").strip()
    kind = request.GET.get("type", "").strip()
    if q: qs = qs.filter(title__icontains=q) | qs.filter(description__icontains=q) | qs.filter(required_skills__icontains=q)
    if location: qs = qs.filter(location__icontains=location)
    if kind: qs = qs.filter(employment_type__iexact=kind)
    data = [{"id": j.pk, "title": j.title, "company": j.company, "location": j.location,
             "type": j.employment_type, "salary": f"{j.salary_min or '—'}–{j.salary_max or '—'}",
             "url": reverse("job_detail", args=[j.slug])} for j in qs.distinct()[:100]]
    return JsonResponse({"jobs": data})

def job_detail(request, slug):
    job = get_object_or_404(JobPosting, slug=slug, status=JobPosting.Status.LIVE)
    referral_code = request.GET.get("ref", "")
    referral = Referral.objects.filter(code=referral_code, job=job).first() if referral_code else None
    form = ApplicationForm()
    if request.method == "POST":
        if not request.user.is_authenticated: return redirect("login")
        if not has_role(request.user, "candidate"): return HttpResponseForbidden("Candidate account required.")
        form = ApplicationForm(request.POST)
        if form.is_valid():
            try:
                app = form.save(commit=False); app.job = job; app.candidate = request.user
                app.referral = referral
                profile = request.user.profile
                app.resume_text = app.resume_text or profile.resume_text
                app.match_score = score_match(job.required_skills, app.resume_text + " " + profile.skills)
                app.save()
                StageTransitionLog.objects.create(application=app, to_stage=app.stage, actor=request.user, note="Application submitted")
                audit(request.user, "application_submitted", app, f"ATS match score: {app.match_score}")
                return redirect("candidate_dashboard")
            except IntegrityError:
                form.add_error(None, "You have already applied to this role.")
    return render(request, "job_detail.html", {"job": job, "form": form, "referral": referral})

def score_match(required, candidate):
    terms = {x.strip().lower() for x in re.split(r"[,;\n]", required) if x.strip()}
    if not terms: return 50
    text = candidate.lower()
    return min(100, round(100 * sum(1 for t in terms if t in text) / len(terms)))

def dashboard(request):
    if not request.user.is_authenticated: return redirect("login")
    r = role(request.user)
    if r in ("employer", "recruiter"): return redirect("employer_dashboard")
    if r == "candidate": return redirect("candidate_dashboard")
    if r in ("compliance", "platform") or request.user.is_superuser: return redirect("compliance_moderation")
    if r == "referrer": return redirect("referrer_dashboard")
    return redirect("job_board")

@login_required
def employer_dashboard(request):
    if not require_role(request.user, "employer", "recruiter"): return HttpResponseForbidden()
    req_form, job_form = RequisitionForm(), JobPostingForm()
    if request.method == "POST":
        action = request.POST.get("action")
        if action == "requisition":
            req_form = RequisitionForm(request.POST)
            if req_form.is_valid():
                obj = req_form.save(commit=False); obj.owner = request.user; obj.status = "submitted"; obj.save()
                audit(request.user, "requisition_submitted", obj); messages.success(request, "Requisition submitted for approval.")
                return redirect("employer_dashboard")
        elif action == "job":
            job_form = JobPostingForm(request.POST)
            if job_form.is_valid():
                obj = job_form.save(commit=False); obj.employer = request.user; obj.company = obj.company or request.user.profile.organization
                obj.status = "draft"; obj.save()
                audit(request.user, "job_draft_created", obj)
                messages.success(request, "Job draft created. Publish after requisition approval.")
                return redirect("employer_dashboard")
    requisitions = Requisition.objects.filter(owner=request.user).order_by("-created_at")
    jobs = JobPosting.objects.filter(employer=request.user).order_by("-created_at")
    apps = Application.objects.filter(job__employer=request.user).select_related("job", "candidate").order_by("-updated_at")
    return render(request, "employer_dashboard.html", locals())

@login_required
def candidate_dashboard(request):
    if not require_role(request.user, "candidate"): return HttpResponseForbidden()
    profile_form = ProfileForm(instance=request.user.profile)
    if request.method == "POST" and request.POST.get("action") == "profile":
        profile_form = ProfileForm(request.POST, instance=request.user.profile)
        if profile_form.is_valid(): profile_form.save(); messages.success(request, "Profile saved.")
    applications = Application.objects.filter(candidate=request.user).select_related("job").prefetch_related("transitions")
    stages = Application.Stage.choices
    return render(request, "candidate_dashboard.html", locals())

@login_required
def referrer_dashboard(request):
    if not require_role(request.user, "referrer"): return HttpResponseForbidden()
    referrals = Referral.objects.filter(referrer=request.user).select_related("job")
    jobs = JobPosting.objects.filter(status="live")
    return render(request, "referrer_dashboard.html", locals())

@login_required
def compliance_moderation(request):
    if not require_role(request.user, "compliance", "platform") and not request.user.is_superuser: return HttpResponseForbidden()
    requisitions = Requisition.objects.all().order_by("-created_at")
    checks = ComplianceRuleCheck.objects.all().order_by("-created_at")[:100]
    flags = FraudFlag.objects.filter(status="open").select_related("job", "user").order_by("-score")
    audit_logs = AuditLog.objects.all()[:100]
    return render(request, "compliance_moderation.html", locals())

@login_required
def application_detail(request, pk):
    app = get_object_or_404(Application.objects.select_related("job", "candidate"), pk=pk)
    allowed = (request.user == app.candidate or app.job.employer_id == request.user.id or
               has_role(request.user, "compliance", "platform") or request.user.is_superuser)
    if not allowed: return HttpResponseForbidden()
    return render(request, "application_detail.html", {"app": app, "stages": Application.Stage.choices})

@login_required
@require_POST
def create_referral(request):
    if not require_role(request.user, "referrer"): return JsonResponse({"error": "Referrer account required"}, status=403)
    job = get_object_or_404(JobPosting, pk=request.POST.get("job_id"), status="live")
    ref, _ = Referral.objects.get_or_create(job=job, referrer=request.user)
    audit(request.user, "referral_link_created", ref)
    return JsonResponse({"url": request.build_absolute_uri(reverse("job_detail", args=[job.slug])) + "?ref=" + ref.code, "code": ref.code})

NEXT = {
 "applied": {"screening", "rejected"}, "screening": {"shortlisted", "rejected"},
 "shortlisted": {"interview", "rejected"}, "interview": {"offer", "rejected"},
 "offer": {"verification", "rejected"}, "verification": {"onboarding", "rejected"},
 "onboarding": {"hired"}, "hired": set(), "rejected": set()
}
@login_required
@require_POST
def transition_application(request, pk):
    app = get_object_or_404(Application.objects.select_related("job"), pk=pk)
    target = request.POST.get("stage", "")
    actor_role = role(request.user)
    employer_actor = app.job.employer_id == request.user.id and actor_role in ("employer", "recruiter")
    compliance_actor = actor_role in ("compliance", "platform") or request.user.is_superuser
    candidate_actor = app.candidate_id == request.user.id
    allowed_actor = employer_actor or compliance_actor or candidate_actor
    if not allowed_actor: return JsonResponse({"error": "Not permitted"}, status=403)
    if target not in NEXT.get(app.stage, set()): return JsonResponse({"error": "Invalid sequential transition"}, status=400)
    if target == "approved": return JsonResponse({"error": "Invalid state"}, status=400)
    if app.stage == "offer" and candidate_actor and target == "verification":
        if request.POST.get("response") not in ("accepted", "countered"):
            return JsonResponse({"error": "Accept or counter the offer first"}, status=400)
        app.candidate_response = request.POST.get("response")
    if target == "offer" and not employer_actor: return JsonResponse({"error": "Employer must issue offer"}, status=403)
    if target == "verification" and not (employer_actor or compliance_actor or candidate_actor):
        return JsonResponse({"error": "Not permitted"}, status=403)
    if target == "onboarding":
        if not app.right_to_work_verified or not app.background_verified:
            return JsonResponse({"error": "Right-to-work and background verification are required"}, status=400)
    if target == "hired":
        tasks = app.onboarding_tasks or {}
        if not tasks or not all(tasks.values()):
            return JsonResponse({"error": "Complete every onboarding task before Day 1"}, status=400)
    old = app.stage; app.stage = target
    if request.POST.get("offer_amount"): app.offer_amount = int(request.POST["offer_amount"])
    if request.POST.get("interview_at"): app.interview_at = request.POST["interview_at"]
    if request.POST.get("note"): app.interview_notes = request.POST["note"]
    app.save()
    StageTransitionLog.objects.create(application=app, from_stage=old, to_stage=target, actor=request.user, note=request.POST.get("note", ""))
    audit(request.user, "application_stage_changed", app, f"{old} → {target}")
    return JsonResponse({"ok": True, "stage": app.get_stage_display(), "stage_code": target})

@login_required
@require_POST
def candidate_offer_response(request, pk):
    app = get_object_or_404(Application, pk=pk, candidate=request.user)
    response = request.POST.get("response")
    if app.stage != "offer" or response not in ("accepted", "countered", "declined"):
        return JsonResponse({"error": "Offer response not available"}, status=400)
    app.candidate_response = response
    if response == "declined":
        old = app.stage; app.stage = "rejected"
        StageTransitionLog.objects.create(application=app, from_stage=old, to_stage="rejected", actor=request.user, note="Offer declined")
    app.save(); audit(request.user, f"offer_{response}", app)
    return JsonResponse({"ok": True, "response": response})

@login_required
@require_POST
def verify_application(request, pk):
    if not require_role(request.user, "compliance", "platform") and not request.user.is_superuser:
        return JsonResponse({"error": "Compliance role required"}, status=403)
    app = get_object_or_404(Application, pk=pk)
    field = request.POST.get("field")
    if field not in ("right_to_work_verified", "background_verified"): return JsonResponse({"error": "Invalid verification"}, status=400)
    setattr(app, field, request.POST.get("value") == "true"); app.save()
    ComplianceRuleCheck.objects.create(subject_type="application", subject_id=app.pk, rule=field,
        passed=getattr(app, field), detail="Manual compliance officer verification", reviewed_by=request.user)
    audit(request.user, "verification_updated", app, field)
    return JsonResponse({"ok": True, "value": getattr(app, field)})

@login_required
@require_POST
def onboarding_task(request, pk):
    app = get_object_or_404(Application, pk=pk, candidate=request.user)
    if app.stage != "onboarding": return JsonResponse({"error": "Onboarding has not started"}, status=400)
    task = request.POST.get("task")
    if task not in ("personal_details", "policy_acknowledgement", "equipment_ready"): return JsonResponse({"error": "Unknown task"}, status=400)
    tasks = app.onboarding_tasks or {}; tasks[task] = request.POST.get("value") == "true"; app.onboarding_tasks = tasks; app.save()
    audit(request.user, "onboarding_task_updated", app, task)
    return JsonResponse({"ok": True, "tasks": tasks})

@login_required
@require_POST
def requisition_decision(request, pk):
    if not require_role(request.user, "compliance", "platform") and not request.user.is_superuser: return JsonResponse({"error": "Forbidden"}, status=403)
    req = get_object_or_404(Requisition, pk=pk)
    decision = request.POST.get("decision")
    if decision not in ("approved", "rejected"): return JsonResponse({"error": "Invalid decision"}, status=400)
    req.status = decision; req.approval_note = request.POST.get("note", "Reviewed by compliance"); req.save()
    audit(request.user, f"requisition_{decision}", req)
    return JsonResponse({"ok": True, "status": decision})

@login_required
@require_POST
def publish_job(request, pk):
    job = get_object_or_404(JobPosting, pk=pk)
    if job.employer_id != request.user.id and not request.user.is_superuser: return JsonResponse({"error": "Forbidden"}, status=403)
    approved = job.requisition and job.requisition.status == "approved"
    # A posting without a requisition is allowed only for demo/admin; all policy checks still apply.
    if job.requisition and not approved: return JsonResponse({"error": "Approved requisition required"}, status=400)
    passed, checks = policy_job(job, request.user)
    flags = fraud_scan(job)
    if not passed or flags:
        job.status = "quarantined" if flags else "draft"; job.save()
        audit(request.user, "job_blocked", job, str(flags or checks))
        return JsonResponse({"ok": False, "error": "Policy or trust-and-safety review blocked publication", "flags": [x[0] for x in flags]}, status=400)
    job.status = "live"; from django.utils import timezone; job.published_at = timezone.now(); job.save()
    audit(request.user, "job_published", job)
    return JsonResponse({"ok": True, "status": "live"})

@login_required
@require_POST
def moderation_action(request, pk):
    if not require_role(request.user, "compliance", "platform") and not request.user.is_superuser: return JsonResponse({"error": "Forbidden"}, status=403)
    flag = get_object_or_404(FraudFlag, pk=pk)
    action = request.POST.get("action")
    if action == "quarantine":
        flag.status = "quarantined"
        if flag.job: flag.job.status = "quarantined"; flag.job.save()
        if flag.user: flag.user.profile.quarantined = True; flag.user.profile.save()
    elif action == "clear": flag.status = "cleared"
    else: return JsonResponse({"error": "Invalid action"}, status=400)
    flag.save(); audit(request.user, f"fraud_{action}", flag)
    return JsonResponse({"ok": True, "status": flag.status})

def login_view(request):
    from django.contrib.auth import authenticate
    from django.contrib.auth.forms import AuthenticationForm
    form = AuthenticationForm(request, data=request.POST or None)
    if request.method == "POST" and form.is_valid():
        login(request, form.get_user()); return redirect("dashboard")
    return render(request, "registration/login.html", {"form": form, "demo_roles": [("employer","Employer"),("recruiter","Recruiter"),("candidate","Candidate"),("referrer","Referrer"),("compliance","Compliance"),("platformadmin","Platform admin")]})

def logout_view(request):
    logout(request); return redirect("job_board")
