from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from marketplace.models import *

class Command(BaseCommand):
    help = "Create demo users, jobs, applications, rules and a flagged listing."
    def handle(self, *args, **kwargs):
        users = {}
        specs = [
            ("employer", "employer", "Northstar Labs", True),
            ("recruiter", "recruiter", "Northstar Labs", True),
            ("candidate", "candidate", "", False),
            ("referrer", "referrer", "", False),
            ("compliance", "compliance", "Public Employment Office", False),
            ("platformadmin", "platform", "Marketplace Trust", True),
        ]
        for username, role, org, verified in specs:
            u, _ = User.objects.get_or_create(username=username, defaults={"email": f"{username}@example.test"})
            u.set_password("DemoPass123!"); u.save()
            p, _ = UserProfile.objects.get_or_create(user=u)
            p.role=role; p.organization=org; p.verified_domain=verified
            p.skills="Python, Django, SQL, JavaScript" if role=="candidate" else p.skills
            p.resume_text="Python Django SQL JavaScript REST APIs testing"
            p.save(); users[username]=u
        users["platformadmin"].is_staff=True; users["platformadmin"].is_superuser=True; users["platformadmin"].save()
        if not Requisition.objects.exists():
            req=Requisition.objects.create(owner=users["employer"], title="Senior Python Engineer", department="Engineering",
                headcount=2, budget_min=1200000, budget_max=1800000, description="Build reliable services.",
                required_skills="Python, Django, SQL", status="approved", approval_note="Seeded approval")
        else: req=Requisition.objects.first()
        if not JobPosting.objects.filter(title="Senior Python Engineer").exists():
            live=JobPosting.objects.create(requisition=req, employer=users["employer"], title="Senior Python Engineer",
                company="Northstar Labs", location="Hyderabad, India", salary_min=1200000, salary_max=1800000,
                description="Build APIs and data services with an inclusive team.", required_skills="Python, Django, SQL",
                status="live")
            live.published_at=__import__("django.utils.timezone", fromlist=["now"]).now(); live.save()
            risky=JobPosting.objects.create(employer=users["employer"], title="Remote Data Entry - Guaranteed Job",
                company="Unverified Global", location="Remote", salary_min=None, salary_max=None,
                description="Pay to apply and send bank login for guaranteed job.", external_url="https://bit.ly/verify-credentials",
                required_skills="Typing", status="quarantined")
            FraudFlag.objects.create(job=risky, reason="Suspicious link and credential-harvesting language", score=98)
            ComplianceRuleCheck.objects.create(subject_type="job", subject_id=risky.pk, rule="salary_transparency", passed=False, detail="Salary range missing")
        live = JobPosting.objects.filter(status="live").first()
        if live:
            stages=["applied","screening","shortlisted","interview","offer","verification","onboarding"]
            for i, stage in enumerate(stages):
                candidate = users["candidate"] if i == 0 else User.objects.get_or_create(
                    username=f"candidate{i+1}", defaults={"email": f"candidate{i+1}@example.test"})[0]
                if i:
                    candidate.set_password("DemoPass123!"); candidate.save()
                    profile, _ = UserProfile.objects.get_or_create(user=candidate)
                    profile.role="candidate"; profile.skills="Python, Django, SQL"; profile.resume_text="Python Django SQL REST APIs"; profile.save()
                app, created=Application.objects.get_or_create(job=live, candidate=candidate, defaults={
                    "stage":stage, "resume_text":"Python Django SQL", "match_score":100,
                    "offer_amount":1500000 if stage in ("offer","verification","onboarding") else None,
                    "right_to_work_verified":stage in ("onboarding",), "background_verified":stage in ("onboarding",),
                    "onboarding_tasks":{"personal_details":True,"policy_acknowledgement":True,"equipment_ready":False} if stage=="onboarding" else {}})
                if created:
                    StageTransitionLog.objects.create(application=app, to_stage="applied", actor=candidate, note="Seeded sample")
                    if stage != "applied": StageTransitionLog.objects.create(application=app, from_stage="applied", to_stage=stage, actor=users["recruiter"], note="Seeded current stage")
            ref, _=Referral.objects.get_or_create(job=live, referrer=users["referrer"])
        self.stdout.write(self.style.SUCCESS("Demo marketplace seeded. Password for all accounts: DemoPass123!"))
