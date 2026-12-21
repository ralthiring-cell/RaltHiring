"""Idempotent management command to seed categories, skills, companies, jobs, and demo users."""
from datetime import date, timedelta
import random

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import User
from applications.models import Application, ApplicationStatusHistory
from companies.models import Company, CompanyReview, EmployerProfile
from core.choices import (
    AlertFrequency,
    ApplicationStatus,
    ApprovalStatus,
    Currency,
    JobStatus,
    JobType,
    NoticePeriod,
    NotificationType,
    UserRole,
    WorkMode,
)
from core.utils import unique_slugify
from jobs.models import Job, JobAlert, JobCategory, JobSkill, SavedJob, SearchHistory, Skill
from notifications.models import Notification
from profiles.models import Education, JobSeekerProfile, WorkExperience
from profiles.selectors import calculate_profile_completion

CATEGORIES = [
    ("IT & Software", "bi-code-slash", "Software engineering, cloud, DevOps, and AI/ML roles."),
    ("Marketing", "bi-briefcase-fill", "Digital marketing, growth, SEO, and brand strategy."),
    ("Sales", "bi-bar-chart-fill", "Enterprise sales, business development, and account management."),
    ("Design", "bi-megaphone-fill", "Product design, UX/UI, visual design, and design systems."),
    ("Finance", "bi-calculator-fill", "Financial analysis, FinTech, accounting, and risk."),
    ("Healthcare", "bi-heart-fill", "Clinical operations, health tech, biotech, and pharma."),
    ("Education", "bi-mortarboard-fill", "EdTech, curriculum design, teaching, and training."),
    ("Engineering", "bi-gear-fill", "Core mechanical, electrical, embedded, and systems engineering."),
]

SKILLS_100 = [
    "Python", "Django", "Django REST Framework", "Java", "Spring Boot",
    "JavaScript", "TypeScript", "React", "Next.js", "Angular",
    "Vue.js", "Node.js", "Express.js", "Go", "Rust",
    "C++", "C#", ".NET Core", "SQL", "MySQL",
    "PostgreSQL", "MongoDB", "Redis", "Elasticsearch", "Kafka",
    "RabbitMQ", "Celery", "Docker", "Kubernetes", "Terraform",
    "AWS", "Azure", "GCP", "Linux", "CI/CD",
    "Git", "GraphQL", "REST APIs", "Microservices", "Distributed Systems",
    "System Design", "Machine Learning", "Deep Learning", "PyTorch", "TensorFlow",
    "NLP", "LLM Engineering", "Data Science", "Pandas", "Apache Spark",
    "Snowflake", "Power BI", "Tableau", "ETL", "Airflow",
    "Cybersecurity", "OAuth2", "JWT", "HTML5", "CSS3",
    "Tailwind CSS", "Bootstrap", "Jest", "Cypress", "Playwright",
    "Selenium", "Manual Testing", "Performance Testing", "UI/UX Design", "Figma",
    "Adobe XD", "Prototyping", "Design Systems", "Product Management", "Product Strategy",
    "Agile", "Scrum", "JIRA", "SEO", "SEM",
    "Performance Marketing", "Google Analytics", "Content Strategy", "Social Media Marketing", "HubSpot",
    "B2B Sales", "Enterprise Sales", "CRM", "Salesforce", "Account Management",
    "Lead Generation", "Financial Modeling", "Valuation", "Excel", "Tally",
    "IFRS", "Risk Management", "Clinical Research", "Healthcare Analytics", "Curriculum Design",
]

COMPANIES_50 = [
    ("Google", "IT & Software", "10,000+", "Bengaluru", "https://careers.google.com"),
    ("Microsoft", "IT & Software", "10,000+", "Hyderabad", "https://careers.microsoft.com"),
    ("TCS", "Consulting & IT", "10,000+", "Mumbai", "https://www.tcs.com"),
    ("Amazon", "E-Commerce & Cloud", "10,000+", "Bengaluru", "https://www.amazon.jobs"),
    ("Infosys Limited", "IT & Software", "10,000+", "Bengaluru", "https://www.infosys.com"),
    ("Accenture", "Consulting & IT", "10,000+", "Bengaluru", "https://www.accenture.com"),
    ("Deloitte India", "Consulting", "5,000+", "Hyderabad", "https://www2.deloitte.com"),
    ("Wipro", "IT & Software", "10,000+", "Bengaluru", "https://www.wipro.com"),
    ("Cognizant", "IT & Software", "10,000+", "Chennai", "https://www.cognizant.com"),
    ("HCLTech", "IT & Software", "10,000+", "Noida", "https://www.hcltech.com"),
    ("Capgemini", "Consulting & IT", "10,000+", "Pune", "https://www.capgemini.com"),
    ("Flipkart", "E-Commerce", "5,000+", "Bengaluru", "https://www.flipkartcareers.com"),
    ("Swiggy", "Food Tech", "1,000-5,000", "Bengaluru", "https://careers.swiggy.com"),
    ("Zomato", "Food Tech", "1,000-5,000", "Gurugram", "https://www.zomato.com/careers"),
    ("HDFC Bank", "Banking & Finance", "10,000+", "Mumbai", "https://www.hdfcbank.com"),
    ("Adobe", "IT & Software", "5,000+", "Noida", "https://www.adobe.com/careers"),
    ("IBM", "IT & Software", "10,000+", "Bengaluru", "https://www.ibm.com/careers"),
    ("Oracle", "IT & Software", "10,000+", "Hyderabad", "https://www.oracle.com/careers"),
    ("Salesforce", "IT & Software", "5,000+", "Hyderabad", "https://www.salesforce.com/careers"),
    ("Zoho", "IT & Software", "5,000+", "Chennai", "https://www.zoho.com/careers"),
    ("Paytm", "FinTech", "1,000-5,000", "Noida", "https://paytm.com/careers"),
    ("Apollo Hospitals", "Healthcare", "10,000+", "Chennai", "https://www.apollohospitals.com"),
    ("ICICI Bank", "Banking & Finance", "10,000+", "Mumbai", "https://www.icicicareers.com"),
    ("Tata Communications", "Telecom", "5,000+", "Pune", "https://www.tatacommunications.com"),
    ("BYJU'S", "Education", "1,000-5,000", "Bengaluru", "https://byjus.com/careers"),
    ("Razorpay", "FinTech", "1,000-5,000", "Bengaluru", "https://razorpay.com/jobs"),
    ("CRED", "FinTech", "500-1,000", "Bengaluru", "https://careers.cred.club"),
    ("PhonePe", "FinTech", "1,000-5,000", "Bengaluru", "https://www.phonepe.com/careers"),
    ("Zerodha", "FinTech", "500-1,000", "Bengaluru", "https://zerodha.com/careers"),
    ("Freshworks", "IT & Software", "1,000-5,000", "Chennai", "https://www.freshworks.com/company/careers"),
    ("Postman", "IT & Software", "500-1,000", "Bengaluru", "https://www.postman.com/company/careers"),
    ("BrowserStack", "IT & Software", "500-1,000", "Mumbai", "https://www.browserstack.com/careers"),
    ("Meesho", "E-Commerce", "1,000-5,000", "Bengaluru", "https://www.meesho.io"),
    ("Nykaa", "E-Commerce", "1,000-5,000", "Mumbai", "https://www.nykaa.com/careers"),
    ("Lenskart", "E-Commerce", "1,000-5,000", "Gurugram", "https://hiring.lenskart.com"),
    ("UpGrad", "Education", "1,000-5,000", "Mumbai", "https://www.upgrad.com/careers"),
    ("Unacademy", "Education", "500-1,000", "Bengaluru", "https://unacademy.com/careers"),
    ("Practo", "Healthcare", "500-1,000", "Bengaluru", "https://www.practo.com/company/careers"),
    ("1mg Tata Health", "Healthcare", "1,000-5,000", "Gurugram", "https://www.1mg.com/jobs"),
    ("PharmEasy", "Healthcare", "1,000-5,000", "Mumbai", "https://pharmeasy.in/careers"),
    ("Airtel Digital", "Telecom", "5,000+", "Gurugram", "https://www.airtel.in/careers"),
    ("Jio Platforms", "Telecom", "10,000+", "Mumbai", "https://careers.jio.com"),
    ("Bosch India", "Engineering", "10,000+", "Bengaluru", "https://www.bosch.in/careers"),
    ("Siemens India", "Engineering", "5,000+", "Pune", "https://www.siemens.com/in/en/company/jobs"),
    ("Larsen & Toubro", "Engineering", "10,000+", "Mumbai", "https://www.larsentoubro.com/corporate/careers"),
    ("Atlassian India", "IT & Software", "1,000-5,000", "Bengaluru", "https://www.atlassian.com/company/careers"),
    ("NVIDIA India", "Engineering", "1,000-5,000", "Pune", "https://www.nvidia.com/en-in/about-nvidia/careers"),
    ("Qualcomm India", "Engineering", "5,000+", "Hyderabad", "https://www.qualcomm.com/company/careers"),
    ("Kotak Mahindra Bank", "Banking & Finance", "10,000+", "Mumbai", "https://www.kotak.com/en/careers.html"),
    ("Bajaj Finserv", "Banking & Finance", "5,000+", "Pune", "https://www.bajajfinserv.in/careers"),
]

LOCATIONS = [
    "Bengaluru", "Hyderabad", "Pune", "Mumbai",
    "Gurugram", "Noida", "Chennai", "Ahmedabad",
]

ROLE_TEMPLATES = {
    "IT & Software": [
        ("Senior Software Engineer", "Engineering", ["Java", "Distributed Systems", "GCP", "Microservices"]),
        ("Full Stack Developer", "Engineering", ["React", "TypeScript", "Node.js", "PostgreSQL"]),
        ("Backend Python Engineer", "Engineering", ["Python", "Django", "Django REST Framework", "MySQL", "Redis"]),
        ("Frontend Developer", "Engineering", ["React", "TypeScript", "Next.js", "Tailwind CSS"]),
        ("Data Scientist", "Data Science", ["Python", "Machine Learning", "PyTorch", "SQL"]),
        ("Cloud DevOps Engineer", "Cloud", ["AWS", "Docker", "Kubernetes", "Terraform", "CI/CD"]),
        ("QA Automation Engineer", "Quality", ["Playwright", "Selenium", "Python", "CI/CD"]),
    ],
    "Marketing": [
        ("Performance Marketing Manager", "Marketing", ["Performance Marketing", "Google Analytics", "SEM", "SEO"]),
        ("Growth Marketing Lead", "Marketing", ["SEO", "HubSpot", "Content Strategy", "Social Media Marketing"]),
        ("Content Strategist", "Content", ["Content Strategy", "SEO", "Google Analytics"]),
    ],
    "Sales": [
        ("Enterprise Account Executive", "Sales", ["Enterprise Sales", "B2B Sales", "Salesforce", "CRM"]),
        ("Business Development Manager", "Sales", ["B2B Sales", "Lead Generation", "Account Management"]),
        ("Inside Sales Specialist", "Sales", ["CRM", "Lead Generation", "HubSpot"]),
    ],
    "Design": [
        ("Senior Product Designer", "Design", ["Figma", "UI/UX Design", "Design Systems", "Prototyping"]),
        ("UI/UX Designer", "Design", ["Figma", "Adobe XD", "UI/UX Design", "CSS3"]),
    ],
    "Finance": [
        ("Senior Financial Analyst", "Finance", ["Financial Modeling", "Valuation", "Excel", "IFRS"]),
        ("Risk & Compliance Analyst", "Finance", ["Risk Management", "SQL", "Excel", "Power BI"]),
    ],
    "Healthcare": [
        ("Healthcare Data Analyst", "Analytics", ["Healthcare Analytics", "SQL", "Python", "Tableau"]),
        ("Clinical Research Associate", "Analytics", ["Clinical Research", "Healthcare Analytics", "Excel"]),
    ],
    "Education": [
        ("Curriculum Architect", "Content", ["Curriculum Design", "Content Strategy", "Product Management"]),
        ("Technical Mentor - Full Stack", "Engineering", ["Python", "React", "JavaScript", "SQL"]),
    ],
    "Engineering": [
        ("Embedded Systems Engineer", "Engineering", ["C++", "Linux", "Python", "System Design"]),
        ("Systems Architect", "Engineering", ["System Design", "C++", "Distributed Systems", "Linux"]),
    ],
}


class Command(BaseCommand):
    help = "Seed RaltHiring with 8 categories, 100 skills, 50 companies, 200 jobs, and demo users."

    @transaction.atomic
    def handle(self, *args, **options):
        rng = random.Random(42)
        now = timezone.now()

        # 1. Seed 8 Categories
        categories_by_name = {}
        for name, icon, desc in CATEGORIES:
            cat, _ = JobCategory.objects.get_or_create(
                name=name,
                defaults={
                    "slug": slugify(name),
                    "icon": icon,
                    "description": desc,
                    "is_active": True,
                },
            )
            categories_by_name[name] = cat

        # 2. Seed 100 Skills
        skills_by_name = {}
        for skill_name in SKILLS_100:
            skill, _ = Skill.objects.get_or_create(
                name=skill_name,
                defaults={"slug": unique_slugify(Skill, skill_name, max_length=100)},
            )
            skills_by_name[skill_name] = skill

        # 3. Seed 50 Companies
        companies = []
        for idx, (name, industry, size, hq, website) in enumerate(COMPANIES_50):
            comp, _ = Company.objects.get_or_create(
                name=name,
                defaults={
                    "slug": slugify(name)[:190],
                    "industry": industry,
                    "company_size": size,
                    "headquarters": hq,
                    "website": website,
                    "description": (
                        f"{name} is a leading {industry} organization headquartered in {hq}, "
                        "hiring talented professionals across India."
                    ),
                    "founded_year": 1995 + (idx % 28),
                    "approval_status": ApprovalStatus.APPROVED,
                    "is_verified": True,
                },
            )
            companies.append(comp)

        # 4. Seed Demo Users (Admin, Employer, Candidate)
        admin_user, created = User.objects.get_or_create(
            email="admin@ralthiring.com",
            defaults={
                "first_name": "Admin",
                "last_name": "RaltHiring",
                "phone": "9000000001",
                "role": UserRole.ADMIN,
                "is_verified": True,
                "is_staff": True,
                "is_superuser": True,
            },
        )
        if created:
            admin_user.set_password("Admin@12345")
            admin_user.save()

        employer_user, created = User.objects.get_or_create(
            email="priya.nair@infosys-demo.com",
            defaults={
                "first_name": "Priya",
                "last_name": "Nair",
                "phone": "9876500002",
                "role": UserRole.EMPLOYER,
                "is_verified": True,
            },
        )
        if created:
            employer_user.set_password("Employer@123")
            employer_user.save()
        infosys_comp = next((c for c in companies if c.name == "Infosys Limited"), companies[0])
        EmployerProfile.objects.get_or_create(
            user=employer_user,
            defaults={
                "company": infosys_comp,
                "designation": "Lead Talent Acquisition",
                "department": "Human Resources",
                "is_primary_contact": True,
            },
        )

        # Create secondary employer for Google / multi-company ownership testing
        google_emp, created = User.objects.get_or_create(
            email="recruiter@google-demo.com",
            defaults={
                "first_name": "Rohan",
                "last_name": "Kapoor",
                "phone": "9876500003",
                "role": UserRole.EMPLOYER,
                "is_verified": True,
            },
        )
        if created:
            google_emp.set_password("Employer@123")
            google_emp.save()
        google_comp = companies[0]
        EmployerProfile.objects.get_or_create(
            user=google_emp,
            defaults={
                "company": google_comp,
                "designation": "Senior Technical Recruiter",
                "department": "Engineering Recruiting",
                "is_primary_contact": True,
            },
        )

        seeker_user, created = User.objects.get_or_create(
            email="aarav.sharma@example.com",
            defaults={
                "first_name": "Aarav",
                "last_name": "Sharma",
                "phone": "9876543210",
                "role": UserRole.JOB_SEEKER,
                "is_verified": True,
            },
        )
        if created:
            seeker_user.set_password("Seeker@123")
            seeker_user.save()

        seeker_profile, _ = JobSeekerProfile.objects.get_or_create(
            user=seeker_user,
            defaults={
                "headline": "Senior Frontend Developer | React • TypeScript • Next.js",
                "summary": (
                    "Frontend engineer with 5 years of experience building scalable, "
                    "accessible web applications using React, TypeScript, and Next.js."
                ),
                "location": "Bengaluru",
                "total_experience_years": 5.0,
                "current_salary_lpa": 18.0,
                "expected_salary_lpa": 24.0,
                "notice_period": NoticePeriod.THIRTY_DAYS,
                "preferred_roles": "Frontend Developer, Full Stack Developer",
                "preferred_locations": "Bengaluru, Pune, Remote",
                "linkedin_url": "https://linkedin.com/in/aaravsharma",
                "github_url": "https://github.com/aaravsharma",
            },
        )
        if not seeker_profile.skills.exists():
            seeker_profile.skills.set([
                skills_by_name[s]
                for s in ("React", "TypeScript", "Next.js", "Tailwind CSS", "Node.js", "REST APIs", "Git", "Jest")
                if s in skills_by_name
            ])
        if not seeker_profile.educations.exists():
            Education.objects.create(
                profile=seeker_profile,
                degree="B.Tech in Computer Science",
                field_of_study="Computer Science",
                institution="VIT University, Vellore",
                start_year=2015,
                end_year=2019,
                grade="8.6 CGPA",
            )
        if not seeker_profile.experiences.exists():
            WorkExperience.objects.create(
                profile=seeker_profile,
                job_title="Senior Frontend Developer",
                company_name="FinEdge Technologies",
                location="Bengaluru",
                start_date=date(2022, 1, 10),
                is_current=True,
                description="Leading frontend architecture for customer onboarding portal.",
            )
        seeker_profile.profile_completion = calculate_profile_completion(seeker_profile)
        seeker_profile.save(update_fields=["profile_completion"])

        # 5. Seed 200 Jobs (4 spotlight featured jobs matching UI + 196 distributed across 50 companies & 8 categories)
        existing_jobs_count = Job.objects.count()
        jobs_created = []
        if existing_jobs_count < 200:
            spotlight_specs = [
                ("Senior Software Engineer", "Google", "IT & Software", "Bengaluru", 3, 6, 25, 40, JobType.FULL_TIME, WorkMode.HYBRID, ["Java", "Distributed Systems", "GCP", "Microservices"]),
                ("Product Manager", "Microsoft", "IT & Software", "Hyderabad", 4, 8, 30, 50, JobType.REMOTE, WorkMode.REMOTE, ["Product Strategy", "Azure", "Agile", "Product Management"]),
                ("Data Scientist", "TCS", "IT & Software", "Mumbai", 2, 5, 18, 35, JobType.FULL_TIME, WorkMode.ON_SITE, ["Python", "Machine Learning", "TensorFlow", "SQL"]),
                ("Full Stack Developer", "Amazon", "IT & Software", "Pune", 3, 7, 20, 45, JobType.FULL_TIME, WorkMode.REMOTE, ["React", "TypeScript", "Node.js", "AWS"]),
            ]

            comp_lookup = {c.name: c for c in companies}
            to_create_count = 200 - existing_jobs_count

            for i in range(to_create_count):
                idx = existing_jobs_count + i
                if idx < len(spotlight_specs):
                    title, comp_name, cat_name, loc, exp_min, exp_max, sal_min, sal_max, jtype, wmode, req_skills = spotlight_specs[idx]
                    company = comp_lookup[comp_name]
                    category = categories_by_name[cat_name]
                    dept = "Engineering"
                    is_featured = True
                else:
                    cat_name = CATEGORIES[idx % len(CATEGORIES)][0]
                    category = categories_by_name[cat_name]
                    company = companies[idx % len(companies)]
                    role_choices = ROLE_TEMPLATES[cat_name]
                    base_title, dept, req_skills = role_choices[idx % len(role_choices)]
                    suffix_variants = ["", " - II", " (Immediate Joiner)", " - Lead", " Specialist"]
                    title = f"{base_title}{suffix_variants[(idx // len(companies)) % len(suffix_variants)]}".strip()
                    loc = LOCATIONS[idx % len(LOCATIONS)]
                    exp_band = [(0, 1), (1, 3), (3, 5), (5, 9)][idx % 4]
                    exp_min, exp_max = exp_band
                    sal_min = 4 + (exp_min * 4) + (idx % 5)
                    sal_max = sal_min + 6 + (idx % 8)
                    jtype = [
                        JobType.FULL_TIME,
                        JobType.FULL_TIME,
                        JobType.HYBRID,
                        JobType.REMOTE,
                        JobType.PART_TIME,
                        JobType.INTERNSHIP,
                    ][idx % 6]
                    wmode = WorkMode.REMOTE if jtype == JobType.REMOTE else [WorkMode.ON_SITE, WorkMode.HYBRID, WorkMode.REMOTE][idx % 3]
                    is_featured = idx < 12

                posted_by = employer_user if company.id == infosys_comp.id else google_emp
                unique_slug = f"{slugify(title)[:140]}-{slugify(company.name)[:30]}-{idx + 1}"[:190]
                posted_at = now - timedelta(hours=(idx % 480) + 1)
                expires_at = now + timedelta(days=30 + (idx % 45))

                job = Job.objects.create(
                    title=title,
                    slug=unique_slug,
                    description=(
                        f"Join {company.name} in {loc} as a {title}. You will partner with "
                        f"high-performing {dept} teams to build reliable, scalable solutions "
                        f"for millions of users across {company.industry}."
                    ),
                    responsibilities=(
                        "Own end-to-end delivery of high-impact initiatives.\n"
                        "Collaborate across product, engineering, and design teams.\n"
                        "Drive quality, observability, and continuous improvement."
                    ),
                    qualifications=(
                        f"Bachelor's or Master's degree in a relevant discipline.\n"
                        f"{exp_min}-{exp_max} years of hands-on industry experience."
                    ),
                    company=company,
                    posted_by=posted_by,
                    category=category,
                    department=dept,
                    education_requirement=["Bachelor's Degree", "Master's Degree", "Diploma"][idx % 3],
                    location=loc,
                    job_type=jtype,
                    work_mode=wmode,
                    experience_min=exp_min,
                    experience_max=exp_max,
                    salary_min=sal_min,
                    salary_max=sal_max,
                    currency=Currency.INR,
                    openings=1 + (idx % 5),
                    status=JobStatus.ACTIVE,
                    is_featured=is_featured,
                    is_approved=True,
                    views_count=rng.randint(25, 650),
                    applications_count=0,
                    posted_at=posted_at,
                    expires_at=expires_at,
                )
                job_skills = []
                for s_name in req_skills:
                    sk = skills_by_name.get(s_name)
                    if sk:
                        job_skills.append(JobSkill(job=job, skill=sk, is_required=True))
                if job_skills:
                    JobSkill.objects.bulk_create(job_skills, ignore_conflicts=True)
                jobs_created.append(job)

        # 6. Seed sample application, saved job, alert, review, search history, notification
        all_jobs = list(Job.objects.order_by("id")[:10])
        if all_jobs and not Application.objects.filter(applicant=seeker_user).exists():
            app1 = Application.objects.create(
                job=all_jobs[0],
                applicant=seeker_user,
                cover_note="Excited to bring 5 years of distributed frontend & systems architecture experience.",
                current_location="Bengaluru",
                notice_period=NoticePeriod.THIRTY_DAYS,
                expected_salary_lpa=28.0,
                status=ApplicationStatus.SHORTLISTED,
            )
            ApplicationStatusHistory.objects.create(
                application=app1,
                from_status="",
                to_status=ApplicationStatus.APPLIED,
                changed_by=seeker_user,
                note="Application submitted.",
            )
            ApplicationStatusHistory.objects.create(
                application=app1,
                from_status=ApplicationStatus.APPLIED,
                to_status=ApplicationStatus.SHORTLISTED,
                changed_by=google_emp,
                note="Strong React + systems background.",
            )
            Job.objects.filter(pk=all_jobs[0].pk).update(applications_count=1)

        if len(all_jobs) >= 4 and not SavedJob.objects.filter(user=seeker_user).exists():
            SavedJob.objects.get_or_create(user=seeker_user, job=all_jobs[0])
            SavedJob.objects.get_or_create(user=seeker_user, job=all_jobs[3])

        if not JobAlert.objects.filter(user=seeker_user).exists():
            JobAlert.objects.create(
                user=seeker_user,
                name="Senior React & Full Stack Bengaluru",
                keyword="Developer",
                location="Bengaluru",
                category=categories_by_name["IT & Software"],
                frequency=AlertFrequency.DAILY,
            )

        if not Notification.objects.filter(recipient=seeker_user).exists():
            Notification.objects.create(
                recipient=seeker_user,
                notification_type=NotificationType.APPLICATION_STATUS,
                title="Application shortlisted",
                message="Your profile was shortlisted for Senior Software Engineer at Google.",
                action_url="/candidate/applications/",
            )
            Notification.objects.create(
                recipient=seeker_user,
                notification_type=NotificationType.JOB_ALERT,
                title="12 new jobs match your skills",
                message="Fresh React and Full Stack roles posted today.",
                action_url="/jobs/",
            )

        if not CompanyReview.objects.filter(reviewer=seeker_user).exists():
            CompanyReview.objects.create(
                company=google_comp,
                reviewer=seeker_user,
                rating=5,
                title="Great engineering culture and impactful projects",
                pros="Smart peers, strong engineering practices, great hybrid flexibility.",
                cons="Large scale processes can move deliberately.",
                job_title="Senior Frontend Developer",
                employment_status=CompanyReview.EMPLOYMENT_CURRENT,
            )

        if not SearchHistory.objects.exists():
            for kw in ("Software Developer", "Data Scientist", "Frontend Developer", "Remote Jobs", "Full Stack Developer"):
                SearchHistory.objects.create(keyword=kw, results_count=20)

        self.stdout.write(
            self.style.SUCCESS(
                f"Seed complete -> Categories: {JobCategory.objects.count()}, "
                f"Skills: {Skill.objects.count()}, Companies: {Company.objects.count()}, "
                f"Jobs: {Job.objects.count()}, Users: {User.objects.count()}"
            )
        )
