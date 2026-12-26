"""Idempotent database seed command for HireHub.

Seeds:
- Master data: industries, departments, skills, Indian locations, education levels, site settings
- 6 users per role (24 total: job_seeker, recruiter, moderator, super_admin)
- 15 realistic Indian companies (mix of verified and unverified)
- 40 realistic Indian jobs with skills, screening questions, featured/urgent flags
- Sample applications with status history and recruiter notes
- Saved jobs, job alerts, company reviews, notifications, career advice articles, daily metrics

Password comes from SEED_DEFAULT_PASSWORD env var (defaults to a dev-only string).
Safe to run multiple times without creating duplicate rows.
"""

from __future__ import annotations

import os
from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from accounts.models import User
from analytics.models import DailyMetricSnapshot, PopularSearchStat
from applications.models import (
    Application,
    ApplicationStatusHistory,
    RecruiterNote,
    ScreeningAnswer,
)
from companies.models import Company, CompanyReview, RecruiterProfile
from core.models import (
    Article,
    Department,
    EducationLevel,
    Industry,
    Location,
    SiteSetting,
    Skill,
)
from jobs.models import Job, JobAlert, JobSkill, SavedJob, ScreeningQuestion
from notifications.models import Notification
from profiles.models import (
    CandidateSkill,
    Education,
    JobSeekerProfile,
    Resume,
    WorkExperience,
)

INDUSTRIES = [
    ("IT & Software", "code"),
    ("FinTech & Banking", "landmark"),
    ("E-Commerce & Retail", "shopping-bag"),
    ("SaaS & Cloud", "cloud"),
    ("Healthcare & HealthTech", "heart-pulse"),
    ("EdTech & Learning", "graduation-cap"),
    ("Consulting & Analytics", "bar-chart-3"),
    ("Manufacturing & EV", "factory"),
]

DEPARTMENTS = [
    "Software Engineering",
    "Data & AI",
    "Product Management",
    "Design & UX",
    "DevOps & Cloud",
    "QA & Testing",
    "Sales & Growth",
    "Marketing",
    "Finance & Accounting",
    "Human Resources",
]

LOCATIONS = [
    ("Bengaluru", "Karnataka", True),
    ("Hyderabad", "Telangana", True),
    ("Pune", "Maharashtra", True),
    ("Mumbai", "Maharashtra", True),
    ("Gurugram", "Haryana", True),
    ("Noida", "Uttar Pradesh", True),
    ("Chennai", "Tamil Nadu", True),
    ("Kolkata", "West Bengal", False),
    ("Ahmedabad", "Gujarat", False),
    ("Kochi", "Kerala", False),
    ("Remote", "Pan-India", True),
]

EDUCATION_LEVELS = [
    ("Diploma", 1),
    ("B.Sc / BCA", 2),
    ("B.Tech / B.E.", 3),
    ("M.Sc / MCA", 4),
    ("M.Tech / M.E.", 5),
    ("MBA / PGDM", 5),
    ("Ph.D.", 6),
]

SKILLS = [
    ("Python", "backend"),
    ("Django", "backend"),
    ("FastAPI", "backend"),
    ("Node.js", "backend"),
    ("Java", "backend"),
    ("Spring Boot", "backend"),
    ("Go", "backend"),
    ("REST API", "backend"),
    ("GraphQL", "backend"),
    ("JavaScript", "frontend"),
    ("TypeScript", "frontend"),
    ("React", "frontend"),
    ("Next.js", "frontend"),
    ("HTML5", "frontend"),
    ("CSS3", "frontend"),
    ("MySQL", "database"),
    ("PostgreSQL", "database"),
    ("MongoDB", "database"),
    ("Redis", "database"),
    ("Elasticsearch", "database"),
    ("Docker", "devops"),
    ("Kubernetes", "devops"),
    ("AWS", "cloud"),
    ("GCP", "cloud"),
    ("Azure", "cloud"),
    ("Terraform", "devops"),
    ("CI/CD", "devops"),
    ("Linux", "devops"),
    ("SQL", "data"),
    ("Pandas", "data"),
    ("Machine Learning", "data"),
    ("Deep Learning", "data"),
    ("NLP", "data"),
    ("Power BI", "data"),
    ("Apache Spark", "data"),
    ("Kafka", "backend"),
    ("Figma", "design"),
    ("UI/UX Design", "design"),
    ("Product Strategy", "product"),
    ("Agile / Scrum", "product"),
    ("Selenium", "qa"),
    ("Playwright", "qa"),
    ("Cybersecurity", "security"),
    ("SEO", "marketing"),
    ("Performance Marketing", "marketing"),
    ("B2B Sales", "sales"),
    ("Financial Modeling", "finance"),
    ("Talent Acquisition", "hr"),
]

# 15 realistic Indian companies (name, industry, hq_city, size, founded, verified, tagline)
COMPANIES = [
    ("ZohoLabs India", "SaaS & Cloud", "Chennai", "5001+", 2005, True, "Cloud software crafted for global teams."),
    ("RazorPayX Systems", "FinTech & Banking", "Bengaluru", "1001-5000", 2014, True, "Powering digital payments across India."),
    ("FlipCart Digital", "E-Commerce & Retail", "Bengaluru", "5001+", 2007, True, "Building India's commerce backbone."),
    ("Infosync Technologies", "IT & Software", "Hyderabad", "5001+", 1998, True, "Enterprise engineering and cloud modernization."),
    ("SwiggyFleet Tech", "E-Commerce & Retail", "Bengaluru", "1001-5000", 2014, True, "Hyperlocal logistics at massive scale."),
    ("CREDWave FinTech", "FinTech & Banking", "Bengaluru", "201-1000", 2018, True, "High-trust financial products for members."),
    ("Freshworks Cloud", "SaaS & Cloud", "Chennai", "1001-5000", 2010, True, "Uncomplicated customer and IT software."),
    ("PractoCare Health", "Healthcare & HealthTech", "Bengaluru", "201-1000", 2012, True, "Digital healthcare for a billion Indians."),
    ("UpGrad Skills", "EdTech & Learning", "Mumbai", "1001-5000", 2015, True, "Lifelong learning and career outcomes."),
    ("ZerodhaTech Broking", "FinTech & Banking", "Bengaluru", "201-1000", 2010, True, "Low-latency retail trading infrastructure."),
    ("DeloittePulse Advisory", "Consulting & Analytics", "Gurugram", "5001+", 2001, True, "Data-driven enterprise transformation."),
    ("OlaVolt Mobility", "Manufacturing & EV", "Pune", "1001-5000", 2017, False, "Accelerating electric mobility engineering."),
    ("MechaCraft Analytics", "Consulting & Analytics", "Noida", "51-200", 2019, False, "Applied AI for retail and supply chains."),
    ("Narmada BioHealth", "Healthcare & HealthTech", "Ahmedabad", "51-200", 2020, False, "Diagnostic workflows powered by ML."),
    ("KochiByte Labs", "IT & Software", "Kochi", "1-50", 2021, False, "Boutique product engineering studio."),
]

# 6 users per role = 24 users total
USERS_BY_ROLE = {
    User.Role.JOB_SEEKER: [
        ("aarav.sharma@hirehub.demo", "Aarav Sharma", "+919876543210"),
        ("ananya.iyer@hirehub.demo", "Ananya Iyer", "+919876543211"),
        ("rohan.verma@hirehub.demo", "Rohan Verma", "+919876543212"),
        ("sneha.patel@hirehub.demo", "Sneha Patel", "+919876543213"),
        ("karthik.reddy@hirehub.demo", "Karthik Reddy", "+919876543214"),
        ("meera.nair@hirehub.demo", "Meera Nair", "+919876543215"),
    ],
    User.Role.RECRUITER: [
        ("priya.hr@hirehub.demo", "Priya Menon", "+919811112201"),
        ("vikram.talent@hirehub.demo", "Vikram Joshi", "+919811112202"),
        ("neha.recruiter@hirehub.demo", "Neha Kulkarni", "+919811112203"),
        ("arjun.hiring@hirehub.demo", "Arjun Malhotra", "+919811112204"),
        ("divya.people@hirehub.demo", "Divya Krishnan", "+919811112205"),
        ("siddharth.hr@hirehub.demo", "Siddharth Bose", "+919811112206"),
    ],
    User.Role.MODERATOR: [
        ("mod.kavya@hirehub.demo", "Kavya Rao", "+919822223301"),
        ("mod.manish@hirehub.demo", "Manish Gupta", "+919822223302"),
        ("mod.pooja@hirehub.demo", "Pooja Deshmukh", "+919822223303"),
        ("mod.nikhil@hirehub.demo", "Nikhil Jain", "+919822223304"),
        ("mod.ritika@hirehub.demo", "Ritika Sen", "+919822223305"),
        ("mod.tarun@hirehub.demo", "Tarun Kapoor", "+919822223306"),
    ],
    User.Role.SUPER_ADMIN: [
        ("admin@hirehub.demo", "HireHub Super Admin", "+919833334401"),
        ("ops.admin@hirehub.demo", "Aditi Sharma", "+919833334402"),
        ("sec.admin@hirehub.demo", "Rajesh Nair", "+919833334403"),
        ("platform.admin@hirehub.demo", "Shruti Banerjee", "+919833334404"),
        ("data.admin@hirehub.demo", "Varun Khanna", "+919833334405"),
        ("infra.admin@hirehub.demo", "Deepak Mehta", "+919833334406"),
    ],
}

# 40 realistic Indian jobs:
# (title, company_idx, city, dept, work_mode, job_type, exp_min, exp_max, exp_lvl, sal_min, sal_max,
#  edu, skills, featured, urgent, days_ago, hide_salary)
JOB_SPECS = [
    ("Senior Python Django Engineer", 0, "Chennai", "Software Engineering", "hybrid", "full_time", 4, 7, "senior", 18, 28, "B.Tech / B.E.", ["Python", "Django", "MySQL", "Redis", "REST API"], True, True, 1, False),
    ("Staff Backend Engineer (Payments)", 1, "Bengaluru", "Software Engineering", "hybrid", "full_time", 7, 12, "lead", 35, 55, "B.Tech / B.E.", ["Go", "Python", "MySQL", "Kafka", "AWS"], True, True, 0, False),
    ("Frontend Engineer (React / TypeScript)", 2, "Bengaluru", "Software Engineering", "hybrid", "full_time", 2, 5, "mid", 14, 24, "B.Tech / B.E.", ["JavaScript", "TypeScript", "React", "Next.js", "CSS3"], True, False, 2, False),
    ("Cloud Solutions Architect (AWS)", 3, "Hyderabad", "DevOps & Cloud", "hybrid", "full_time", 6, 10, "senior", 26, 40, "B.Tech / B.E.", ["AWS", "Terraform", "Kubernetes", "Docker", "Linux"], True, False, 3, False),
    ("SDE II - Distributed Logistics", 4, "Bengaluru", "Software Engineering", "onsite", "full_time", 3, 6, "mid", 22, 34, "B.Tech / B.E.", ["Java", "Spring Boot", "Kafka", "PostgreSQL", "Redis"], True, True, 1, False),
    ("Senior iOS / Platform Backend Dev", 5, "Bengaluru", "Software Engineering", "onsite", "full_time", 4, 8, "senior", 30, 48, "B.Tech / B.E.", ["Go", "MySQL", "Redis", "REST API", "Docker"], True, False, 2, False),
    ("Principal Product Manager - SaaS", 6, "Chennai", "Product Management", "hybrid", "full_time", 8, 12, "lead", 38, 56, "MBA / PGDM", ["Product Strategy", "Agile / Scrum", "SQL", "Power BI"], False, False, 4, False),
    ("Data Scientist (Clinical NLP)", 7, "Bengaluru", "Data & AI", "hybrid", "full_time", 3, 6, "mid", 16, 26, "M.Tech / M.E.", ["Python", "Machine Learning", "NLP", "Deep Learning", "SQL"], False, True, 1, False),
    ("Performance Marketing Lead", 8, "Mumbai", "Marketing", "hybrid", "full_time", 4, 7, "senior", 14, 22, "MBA / PGDM", ["Performance Marketing", "SEO", "Power BI"], False, False, 5, False),
    ("Low-Latency Systems Engineer", 9, "Bengaluru", "Software Engineering", "remote", "full_time", 3, 7, "senior", 24, 42, "B.Tech / B.E.", ["Go", "PostgreSQL", "Linux", "Redis", "Kafka"], True, True, 0, False),
    ("Junior Python Developer", 0, "Remote", "Software Engineering", "remote", "full_time", 0, 2, "fresher", 5, 9, "B.Tech / B.E.", ["Python", "Django", "SQL", "HTML5", "CSS3"], False, False, 3, False),
    ("DevOps & SRE Engineer", 1, "Bengaluru", "DevOps & Cloud", "hybrid", "full_time", 3, 6, "mid", 18, 28, "B.Tech / B.E.", ["Kubernetes", "Docker", "Terraform", "CI/CD", "AWS"], False, True, 2, False),
    ("QA Automation Engineer (Playwright)", 2, "Hyderabad", "QA & Testing", "hybrid", "full_time", 2, 5, "mid", 10, 16, "B.Tech / B.E.", ["Playwright", "Selenium", "JavaScript", "CI/CD"], False, False, 6, False),
    ("Full Stack Developer (Node + React)", 3, "Pune", "Software Engineering", "hybrid", "full_time", 2, 5, "mid", 12, 20, "B.Sc / BCA", ["Node.js", "React", "TypeScript", "MongoDB", "REST API"], False, False, 4, False),
    ("Machine Learning Engineer", 4, "Bengaluru", "Data & AI", "hybrid", "full_time", 2, 5, "mid", 18, 30, "M.Tech / M.E.", ["Python", "Machine Learning", "Pandas", "Apache Spark", "SQL"], False, False, 5, False),
    ("Lead UX/UI Designer", 5, "Bengaluru", "Design & UX", "onsite", "full_time", 5, 9, "senior", 25, 40, "B.Sc / BCA", ["Figma", "UI/UX Design", "Product Strategy"], True, False, 2, False),
    ("Site Reliability Engineer (GCP)", 6, "Hyderabad", "DevOps & Cloud", "remote", "full_time", 4, 8, "senior", 20, 32, "B.Tech / B.E.", ["GCP", "Kubernetes", "Terraform", "Python", "Linux"], False, False, 7, False),
    ("Backend Engineer (FastAPI)", 7, "Pune", "Software Engineering", "remote", "full_time", 2, 4, "junior", 11, 18, "B.Tech / B.E.", ["Python", "FastAPI", "PostgreSQL", "Docker", "Redis"], False, False, 3, False),
    ("Enterprise B2B Sales Manager", 8, "Gurugram", "Sales & Growth", "onsite", "full_time", 4, 8, "senior", 15, 25, "MBA / PGDM", ["B2B Sales", "Product Strategy", "Agile / Scrum"], False, True, 1, False),
    ("Security Engineer (AppSec)", 9, "Bengaluru", "DevOps & Cloud", "remote", "full_time", 3, 6, "mid", 22, 34, "B.Tech / B.E.", ["Cybersecurity", "Python", "Linux", "AWS", "CI/CD"], False, False, 8, False),
    ("Data Engineering Consultant", 10, "Gurugram", "Data & AI", "hybrid", "full_time", 3, 7, "mid", 16, 26, "B.Tech / B.E.", ["Apache Spark", "Python", "SQL", "Azure", "Power BI"], False, False, 6, False),
    ("Embedded Firmware Engineer (EV)", 11, "Pune", "Software Engineering", "onsite", "full_time", 2, 6, "mid", 12, 21, "B.Tech / B.E.", ["Python", "Linux", "CI/CD", "REST API"], False, True, 2, False),
    ("Analytics Intern - Python/SQL", 12, "Noida", "Data & AI", "hybrid", "internship", 0, 1, "fresher", 3, 5, "B.Sc / BCA", ["Python", "SQL", "Pandas", "Power BI"], False, False, 1, False),
    ("Healthcare QA Analyst", 13, "Ahmedabad", "QA & Testing", "onsite", "full_time", 1, 3, "junior", 5, 9, "B.Sc / BCA", ["Selenium", "SQL", "REST API"], False, False, 9, False),
    ("React Frontend Intern", 14, "Kochi", "Software Engineering", "remote", "internship", 0, 1, "fresher", 2.4, 4, "B.Tech / B.E.", ["JavaScript", "React", "HTML5", "CSS3"], False, False, 2, False),
    ("Engineering Manager (Platform)", 1, "Bengaluru", "Software Engineering", "hybrid", "full_time", 9, 14, "lead", 45, 70, "B.Tech / B.E.", ["Python", "Java", "AWS", "Kubernetes", "Agile / Scrum"], True, False, 4, True),
    ("Financial Planning Analyst", 10, "Mumbai", "Finance & Accounting", "hybrid", "full_time", 2, 5, "mid", 10, 18, "MBA / PGDM", ["Financial Modeling", "SQL", "Power BI"], False, False, 10, False),
    ("Senior Technical Recruiter", 3, "Hyderabad", "Human Resources", "hybrid", "full_time", 3, 6, "mid", 8, 14, "MBA / PGDM", ["Talent Acquisition", "Agile / Scrum"], False, False, 5, False),
    ("Elasticsearch Platform Engineer", 2, "Bengaluru", "DevOps & Cloud", "hybrid", "full_time", 4, 8, "senior", 24, 38, "B.Tech / B.E.", ["Elasticsearch", "Kafka", "Java", "Docker", "AWS"], False, False, 7, False),
    ("GraphQL API Engineer", 6, "Chennai", "Software Engineering", "remote", "contract", 3, 6, "mid", 15, 24, "B.Tech / B.E.", ["Node.js", "GraphQL", "TypeScript", "PostgreSQL"], False, False, 3, False),
    ("Technical Writer (Freelance)", 0, "Remote", "Product Management", "remote", "freelance", 2, 6, "mid", 6, 12, "B.Sc / BCA", ["SEO", "REST API", "HTML5"], False, False, 12, False),
    ("Product Designer - Growth", 4, "Bengaluru", "Design & UX", "hybrid", "full_time", 2, 4, "junior", 13, 21, "B.Sc / BCA", ["Figma", "UI/UX Design", "HTML5", "CSS3"], False, False, 4, False),
    ("Senior Java Microservices Lead", 3, "Kolkata", "Software Engineering", "hybrid", "full_time", 6, 10, "senior", 18, 28, "B.Tech / B.E.", ["Java", "Spring Boot", "MySQL", "Kafka", "Docker"], False, False, 8, False),
    ("Growth Analyst (Part-Time)", 8, "Remote", "Marketing", "remote", "part_time", 1, 3, "junior", 4, 7, "B.Sc / BCA", ["SQL", "SEO", "Power BI", "Pandas"], False, False, 11, False),
    ("VP of Engineering", 5, "Bengaluru", "Software Engineering", "onsite", "full_time", 12, 18, "executive", 75, 110, "B.Tech / B.E.", ["Product Strategy", "AWS", "Python", "Go"], True, False, 14, True),
    ("Azure Cloud Administrator", 10, "Noida", "DevOps & Cloud", "hybrid", "full_time", 3, 6, "mid", 12, 19, "B.Tech / B.E.", ["Azure", "Terraform", "Linux", "CI/CD"], False, False, 6, False),
    ("Battery Telemetry Data Engineer", 11, "Pune", "Data & AI", "onsite", "full_time", 3, 5, "mid", 14, 22, "B.Tech / B.E.", ["Python", "Apache Spark", "PostgreSQL", "AWS"], False, False, 5, False),
    ("AI Research Associate", 12, "Gurugram", "Data & AI", "remote", "full_time", 1, 3, "junior", 10, 17, "M.Tech / M.E.", ["Deep Learning", "NLP", "Python", "Machine Learning"], False, True, 0, False),
    ("Bioinformatics Software Engineer", 13, "Ahmedabad", "Software Engineering", "hybrid", "full_time", 2, 5, "mid", 9, 16, "M.Sc / MCA", ["Python", "FastAPI", "PostgreSQL", "Docker"], False, False, 9, False),
    ("Full Stack Engineer (Django + JS)", 14, "Kochi", "Software Engineering", "remote", "full_time", 2, 4, "junior", 8, 15, "B.Tech / B.E.", ["Python", "Django", "JavaScript", "MySQL", "CSS3"], False, True, 1, False),
]

ARTICLES = [
    ("How to Crack System Design Interviews in 2026", "Interviews", "A structured framework for requirement scoping, scaling bottlenecks, and trade-offs.", 7),
    ("Writing an ATS-Friendly Resume That Recruiters Read", "Resume Tips", "Concrete formatting rules, quantified impact bullets, and keyword hygiene.", 5),
    ("Negotiating Your CTC Package in India: LPA Breakdown", "Salary & Offers", "Understanding fixed pay, variable bonus, ESOPs, and joining perks.", 6),
    ("Switching from Service-Based to Product Companies", "Career Growth", "A 90-day preparation roadmap covering DSA, backend depth, and portfolio projects.", 8),
    ("Remote vs Hybrid Work: Picking the Right Culture", "Workplace", "Questions to ask hiring managers before signing your offer letter.", 4),
    ("SQL Indexing Mistakes That Slow Down Production APIs", "Engineering", "Composite index order, covering indexes, and avoiding full table scans.", 6),
]


class Command(BaseCommand):
    help = "Seed HireHub database idempotently with realistic Indian job portal data."

    @transaction.atomic
    def handle(self, *args, **options) -> None:
        default_password = os.environ.get("SEED_DEFAULT_PASSWORD", "HireHub@2026!")
        now = timezone.now()

        # 1. Master data
        industries = {}
        for order, (name, icon) in enumerate(INDUSTRIES):
            obj, _ = Industry.all_objects.update_or_create(
                slug=slugify(name),
                defaults={"name": name, "icon": icon, "display_order": order, "is_deleted": False},
            )
            industries[name] = obj

        departments = {}
        for order, name in enumerate(DEPARTMENTS):
            obj, _ = Department.all_objects.update_or_create(
                slug=slugify(name),
                defaults={"name": name, "display_order": order, "is_deleted": False},
            )
            departments[name] = obj

        locations = {}
        for city, state, popular in LOCATIONS:
            obj, _ = Location.all_objects.update_or_create(
                slug=slugify(city),
                defaults={
                    "city": city,
                    "state": state,
                    "country": "India",
                    "is_popular": popular,
                    "is_deleted": False,
                },
            )
            locations[city] = obj

        edu_levels = {}
        for name, rank in EDUCATION_LEVELS:
            obj, _ = EducationLevel.all_objects.update_or_create(
                slug=slugify(name),
                defaults={"name": name, "rank": rank, "is_deleted": False},
            )
            edu_levels[name] = obj

        skills = {}
        for name, category in SKILLS:
            obj, _ = Skill.all_objects.update_or_create(
                slug=slugify(name),
                defaults={"name": name, "category": category, "is_deleted": False},
            )
            skills[name] = obj

        # 2. Users (6 per role = 24)
        users_map: dict[str, list[User]] = {}
        for role, rows in USERS_BY_ROLE.items():
            users_map[role] = []
            for email, full_name, phone in rows:
                user, created = User.all_objects.update_or_create(
                    email=email,
                    defaults={
                        "full_name": full_name,
                        "phone": phone,
                        "role": role,
                        "is_active": True,
                        "is_staff": role in {User.Role.MODERATOR, User.Role.SUPER_ADMIN},
                        "is_superuser": role == User.Role.SUPER_ADMIN and email == "admin@hirehub.demo",
                        "is_email_verified": True,
                        "email_verified_at": now,
                        "is_deleted": False,
                    },
                )
                if created or not user.has_usable_password():
                    user.set_password(default_password)
                    user.save(update_fields=["password"])
                users_map[role].append(user)

        # 3. 15 realistic Indian companies
        companies: list[Company] = []
        for idx, (name, ind_name, hq_city, size, founded, verified, tagline) in enumerate(COMPANIES):
            comp, _ = Company.all_objects.update_or_create(
                slug=slugify(name),
                defaults={
                    "name": name,
                    "tagline": tagline,
                    "description": f"{name} is a leading {ind_name} organization headquartered in {hq_city}.",
                    "industry": industries[ind_name],
                    "hq_location": locations[hq_city],
                    "company_size": size,
                    "founded_year": founded,
                    "website": f"https://www.{slugify(name)}.in",
                    "is_verified": verified,
                    "verified_at": now if verified else None,
                    "avg_rating": Decimal(str(round(3.8 + (idx % 10) * 0.12, 2))),
                    "is_deleted": False,
                },
            )
            companies.append(comp)

        # Link the 6 recruiters to the first 6 companies
        for idx, rec_user in enumerate(users_map[User.Role.RECRUITER]):
            RecruiterProfile.objects.update_or_create(
                user=rec_user,
                defaults={
                    "company": companies[idx],
                    "designation": "Senior Talent Acquisition Partner",
                    "is_company_admin": True,
                },
            )

        # 4. Job seeker profiles, skills, education, work experience & placeholder resume meta
        seekers = users_map[User.Role.JOB_SEEKER]
        seeker_profiles = []
        seeker_headlines = [
            ("Senior Backend Engineer | Python, Django, MySQL", 5.5, 16, 24, "Bengaluru"),
            ("Frontend Developer | React, TypeScript, Design Systems", 3.5, 11, 17, "Hyderabad"),
            ("Data Scientist | ML, NLP, Python & SQL", 4.0, 14, 21, "Pune"),
            ("Full Stack Engineer | Node.js, React, AWS", 2.5, 9, 15, "Mumbai"),
            ("DevOps / SRE | Kubernetes, Terraform, GCP", 6.0, 20, 30, "Gurugram"),
            ("Software Engineer Fresher | Python & Web Dev", 0.5, 4, 7, "Kochi"),
        ]
        for idx, user in enumerate(seekers):
            headline, exp_yrs, cur_ctc, exp_ctc, city = seeker_headlines[idx]
            profile, _ = JobSeekerProfile.all_objects.update_or_create(
                user=user,
                defaults={
                    "headline": headline,
                    "summary": f"{headline}. Passionate about building reliable, scalable products.",
                    "location": locations[city],
                    "total_experience_years": Decimal(str(exp_yrs)),
                    "current_ctc_lpa": Decimal(str(cur_ctc)),
                    "expected_ctc_lpa": Decimal(str(exp_ctc)),
                    "notice_period": JobSeekerProfile.NoticePeriod.DAYS_30,
                    "linkedin_url": f"https://www.linkedin.com/in/{slugify(user.full_name)}",
                    "github_url": f"https://github.com/{slugify(user.full_name)}",
                    "profile_completion_pct": 85,
                    "is_deleted": False,
                },
            )
            seeker_profiles.append(profile)

            for sk_name in ["Python", "Django", "SQL", "JavaScript", "Docker"][: 3 + (idx % 3)]:
                CandidateSkill.objects.update_or_create(
                    profile=profile,
                    skill=skills[sk_name],
                    defaults={"proficiency": CandidateSkill.Proficiency.ADVANCED, "years_used": Decimal("2.5")},
                )

            Education.objects.get_or_create(
                profile=profile,
                institution="Indian Institute of Technology (Seed Demo)",
                defaults={
                    "education_level": edu_levels["B.Tech / B.E."],
                    "field_of_study": "Computer Science & Engineering",
                    "start_year": 2016 + (idx % 4),
                    "end_year": 2020 + (idx % 4),
                    "grade": "8.4 CGPA",
                },
            )

            WorkExperience.objects.get_or_create(
                profile=profile,
                company_name=companies[idx].name,
                job_title=headline.split("|")[0].strip(),
                defaults={
                    "location_text": city,
                    "start_date": date(2022, 6, 1),
                    "is_current": True,
                    "description": "Designed and scaled core web services with strict SLA targets.",
                },
            )

            Resume.all_objects.get_or_create(
                profile=profile,
                sha256_hash=f"seed-resume-sha256-{idx:04d}",
                defaults={
                    "title": f"{user.full_name} Resume 2026",
                    "original_filename": f"{slugify(user.full_name)}_resume.pdf",
                    "file": f"resumes/seed/{slugify(user.full_name)}.pdf",
                    "mime_type": "application/pdf",
                    "file_size_bytes": 184320,
                    "is_default": True,
                    "virus_scan_status": Resume.ScanStatus.CLEAN,
                    "parse_status": Resume.ParseStatus.DONE,
                    "parsed_data": {"skills": ["Python", "SQL", "REST API"], "years": float(exp_yrs)},
                },
            )

        # 5. 40 realistic Indian jobs
        jobs: list[Job] = []
        recruiters = users_map[User.Role.RECRUITER]
        for idx, spec in enumerate(JOB_SPECS):
            (
                title, comp_idx, city, dept_name, work_mode, job_type,
                exp_min, exp_max, exp_lvl, sal_min, sal_max, edu_name,
                skill_names, featured, urgent, days_ago, hide_salary,
            ) = spec
            company = companies[comp_idx]
            slug = slugify(f"{title}-{company.name}")[:200]
            job, _ = Job.all_objects.update_or_create(
                slug=slug,
                defaults={
                    "title": title,
                    "company": company,
                    "created_by": recruiters[comp_idx % len(recruiters)],
                    "description": (
                        f"Join {company.name} in {city} as a {title}. You will architect, build, "
                        "and operate high-throughput systems serving millions of users across India."
                    ),
                    "requirements": (
                        f"• {exp_min}–{exp_max} years of hands-on experience in {', '.join(skill_names[:3])}.\n"
                        "• Strong fundamentals in system design, security, and automated testing.\n"
                        "• Clear written and verbal communication skills."
                    ),
                    "benefits": (
                        "• Competitive compensation + performance bonus.\n"
                        "• Comprehensive health insurance for family.\n"
                        "• Flexible hybrid policy & annual learning stipend."
                    ),
                    "location": locations[city],
                    "industry": company.industry,
                    "department": departments[dept_name],
                    "education": edu_levels[edu_name],
                    "work_mode": work_mode,
                    "job_type": job_type,
                    "experience_min": exp_min,
                    "experience_max": exp_max,
                    "experience_level": exp_lvl,
                    "salary_min_lpa": Decimal(str(sal_min)),
                    "salary_max_lpa": Decimal(str(sal_max)),
                    "hide_salary": hide_salary,
                    "openings": 1 + (idx % 4),
                    "is_featured": featured,
                    "is_urgent": urgent,
                    "status": Job.Status.PUBLISHED,
                    "published_at": now - timedelta(days=days_ago),
                    "expires_at": now + timedelta(days=45 - (idx % 20)),
                    "views_count": 40 + (idx * 17) % 320,
                    "is_deleted": False,
                },
            )
            jobs.append(job)

            for sk_idx, sk_name in enumerate(skill_names):
                JobSkill.objects.update_or_create(
                    job=job,
                    skill=skills[sk_name],
                    defaults={"is_required": sk_idx < 3},
                )

            if idx % 3 == 0:
                ScreeningQuestion.objects.get_or_create(
                    job=job,
                    display_order=1,
                    defaults={
                        "question_text": "What is your current notice period (in days)?",
                        "question_type": ScreeningQuestion.QuestionType.NUMBER,
                        "is_required": True,
                    },
                )
                ScreeningQuestion.objects.get_or_create(
                    job=job,
                    display_order=2,
                    defaults={
                        "question_text": "Are you comfortable working in this role's work mode?",
                        "question_type": ScreeningQuestion.QuestionType.YES_NO,
                        "is_required": True,
                    },
                )

        # Update company active job counts
        for comp in companies:
            comp.active_jobs_count = comp.jobs.filter(status=Job.Status.PUBLISHED).count()
            comp.save(update_fields=["active_jobs_count"])

        # 6. Sample applications, status history, notes & screening answers
        sample_statuses = [
            Application.Status.APPLIED,
            Application.Status.VIEWED,
            Application.Status.SHORTLISTED,
            Application.Status.INTERVIEW,
            Application.Status.OFFERED,
            Application.Status.REJECTED,
        ]
        for idx, profile in enumerate(seeker_profiles):
            default_resume = profile.resumes.first()
            for j_offset in range(2):
                job = jobs[(idx * 2 + j_offset) % len(jobs)]
                target_status = sample_statuses[(idx + j_offset) % len(sample_statuses)]
                app, created = Application.all_objects.get_or_create(
                    job=job,
                    candidate=profile.user,
                    defaults={
                        "resume": default_resume,
                        "cover_letter": f"Excited to apply for the {job.title} role at {job.company.name}.",
                        "status": target_status,
                        "expected_ctc_lpa": profile.expected_ctc_lpa,
                        "notice_period_snapshot": profile.notice_period,
                        "is_deleted": False,
                    },
                )
                if created:
                    ApplicationStatusHistory.objects.create(
                        application=app,
                        from_status="",
                        to_status=Application.Status.APPLIED,
                        changed_by=profile.user,
                        note="Application submitted via HireHub portal.",
                    )
                    if target_status != Application.Status.APPLIED:
                        ApplicationStatusHistory.objects.create(
                            application=app,
                            from_status=Application.Status.APPLIED,
                            to_status=target_status,
                            changed_by=recruiters[0],
                            note=f"Moved to {target_status} during initial screening.",
                        )
                    RecruiterNote.objects.create(
                        application=app,
                        author=recruiters[0],
                        body="Strong core fundamentals; verify availability for panel round.",
                    )
                    first_q = job.screening_questions.first()
                    if first_q:
                        ScreeningAnswer.objects.get_or_create(
                            application=app,
                            question=first_q,
                            defaults={"answer_text": "30"},
                        )

        # Refresh job application counts
        for job in jobs:
            cnt = job.applications.count()
            if job.applications_count != cnt:
                job.applications_count = cnt
                job.save(update_fields=["applications_count"])

        # 7. Saved jobs, alerts, company reviews, notifications, articles
        for idx, user in enumerate(seekers):
            SavedJob.objects.get_or_create(user=user, job=jobs[idx])
            SavedJob.objects.get_or_create(user=user, job=jobs[idx + 6])
            JobAlert.all_objects.get_or_create(
                user=user,
                name="Python & Backend Roles",
                defaults={
                    "keywords": "Python",
                    "filters": {"work_mode": ["hybrid", "remote"]},
                    "frequency": JobAlert.Frequency.DAILY,
                    "is_active": True,
                },
            )
            Notification.objects.get_or_create(
                user=user,
                title="Welcome to HireHub!",
                defaults={
                    "notif_type": Notification.Type.SYSTEM,
                    "body": "Complete your profile and upload your latest resume to unlock 1-click apply.",
                    "link": "/user/profile.html",
                },
            )

        moderator = users_map[User.Role.MODERATOR][0]
        for idx, comp in enumerate(companies[:6]):
            CompanyReview.all_objects.get_or_create(
                company=comp,
                author=seekers[idx],
                defaults={
                    "rating": 4 if idx % 2 == 0 else 5,
                    "title": "Great engineering ownership and supportive peers",
                    "pros": "Strong technical culture, modern tooling, and hybrid flexibility.",
                    "cons": "Release weeks can be fast-paced during quarterly goals.",
                    "employment_role": "Software Engineer",
                    "status": CompanyReview.Status.APPROVED,
                    "moderated_by": moderator,
                    "moderated_at": now,
                },
            )

        admin_user = users_map[User.Role.SUPER_ADMIN][0]
        for idx, (title, category, excerpt, read_mins) in enumerate(ARTICLES):
            Article.all_objects.update_or_create(
                slug=slugify(title),
                defaults={
                    "title": title,
                    "category": category,
                    "excerpt": excerpt,
                    "body": f"<p>{excerpt}</p><p>Follow a consistent weekly plan, measure outcomes, and iterate based on real interview feedback.</p>",
                    "author": admin_user,
                    "read_time_minutes": read_mins,
                    "status": Article.Status.PUBLISHED,
                    "published_at": now - timedelta(days=idx * 3),
                    "is_deleted": False,
                },
            )

        # 8. Site settings
        site_settings = [
            ("site_name", "HireHub", SiteSetting.ValueType.STRING, "Public brand name", True),
            ("default_job_expiry_days", "30", SiteSetting.ValueType.INTEGER, "Default expiry window", False),
            ("maintenance_mode", "false", SiteSetting.ValueType.BOOLEAN, "Toggle maintenance banner", True),
            ("max_resume_size_mb", "5", SiteSetting.ValueType.INTEGER, "Resume upload cap (MB)", True),
        ]
        for key, value, vtype, desc, is_public in site_settings:
            SiteSetting.objects.update_or_create(
                key=key,
                defaults={"value": value, "value_type": vtype, "description": desc, "is_public": is_public, "updated_by": admin_user},
            )

        # 9. Popular search tags + 14 days of platform KPI snapshots
        for kw, count in [
            ("Python Django", 420),
            ("React", 385),
            ("Remote", 340),
            ("Data Scientist", 290),
            ("DevOps AWS", 245),
            ("Fresher", 210),
        ]:
            PopularSearchStat.objects.update_or_create(keyword=kw, defaults={"search_count": count})

        today = timezone.localdate()
        for days_back in range(14):
            d = today - timedelta(days=days_back)
            DailyMetricSnapshot.objects.update_or_create(
                metric_date=d,
                scope=DailyMetricSnapshot.Scope.PLATFORM,
                scope_key="platform",
                defaults={
                    "company": None,
                    "new_signups": 12 + (days_back * 3) % 18,
                    "jobs_published": 2 + (days_back % 5),
                    "applications_count": 35 + (days_back * 7) % 45,
                    "shortlisted_count": 8 + (days_back * 2) % 12,
                    "interviews_count": 4 + (days_back % 6),
                    "offers_count": 1 + (days_back % 3),
                    "job_views_count": 420 + (days_back * 31) % 280,
                },
            )

        from profiles.seed_assessments import seed_assessments_and_interviews

        seed_assessments_and_interviews(self.stdout)

        self.stdout.write(
            self.style.SUCCESS(
                "Seed complete: "
                f"{User.objects.count()} users, "
                f"{Company.objects.count()} companies, "
                f"{Job.objects.count()} jobs, "
                f"{Application.objects.count()} applications, "
                f"{Article.objects.count()} articles."
            )
        )
