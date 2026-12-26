"""Idempotent seed data for Skill Assessments, Verified Badges, and sample Interviews."""

from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from accounts.models import User
from applications.models import Application, Interview
from core.models import Skill
from profiles.assessment_models import (
    AssessmentQuestion,
    SkillAssessment,
    VerifiedSkillBadge,
)

ASSESSMENTS_DATA = [
    {
        "skill_name": "Python",
        "slug": "python-backend-engineering",
        "title": "Python Backend Engineering",
        "description": "Core Python data structures, memory model, generators, async I/O, and clean idioms.",
        "difficulty": SkillAssessment.Difficulty.INTERMEDIATE,
        "duration_minutes": 8,
        "pass_percentage": 67,
        "questions": [
            (
                "Which Python data structure guarantees average O(1) lookup by key and preserves insertion order in Python 3.7+?",
                ["list", "dict", "tuple", "frozenset"],
                1,
                "Since Python 3.7, dict preserves insertion order as a language guarantee with hash-table O(1) lookups.",
            ),
            (
                "What does a Python generator function return when called?",
                ["A list of all yielded values", "A generator iterator object", "A tuple of results", "None"],
                1,
                "Calling a function with yield returns a lazy generator iterator that produces values on demand.",
            ),
            (
                "What is the time complexity of checking membership `x in s` for a Python `set` on average?",
                ["O(n)", "O(log n)", "O(1)", "O(n log n)"],
                2,
                "Sets are hash-based, giving average O(1) membership checks.",
            ),
            (
                "Which statement best describes the Python GIL in CPython?",
                [
                    "It prevents multiprocessing from using multiple CPU cores",
                    "It allows only one native thread to execute Python bytecode at a time per process",
                    "It disables async/await concurrency",
                    "It encrypts memory allocations across threads",
                ],
                1,
                "The GIL serializes Python bytecode execution inside a single process; multiprocessing bypasses it.",
            ),
            (
                "Why should you avoid using a mutable list `[]` as a default function argument?",
                [
                    "Python raises a SyntaxError at import time",
                    "The same list object is shared across calls that omit the argument",
                    "Lists cannot store strings inside defaults",
                    "It makes recursion impossible",
                ],
                1,
                "Default argument expressions are evaluated once at function definition time.",
            ),
            (
                "Which context manager protocol methods are required for a class used in a `with` statement?",
                ["__init__ and __del__", "__enter__ and __exit__", "__iter__ and __next__", "__open__ and __close__"],
                1,
                "__enter__ acquires the resource and __exit__ handles cleanup even if exceptions occur.",
            ),
        ],
    },
    {
        "skill_name": "Django",
        "slug": "django-rest-apis",
        "title": "Django & REST Framework",
        "description": "ORM optimization (N+1 prevention), transactions, migrations, DRF permissions, and security.",
        "difficulty": SkillAssessment.Difficulty.INTERMEDIATE,
        "duration_minutes": 8,
        "pass_percentage": 67,
        "questions": [
            (
                "Which QuerySet method uses a SQL JOIN to eagerly load a ForeignKey or OneToOne relation?",
                ["prefetch_related()", "select_related()", "defer()", "only()"],
                1,
                "select_related follows single-valued relations using a single SQL JOIN.",
            ),
            (
                "How do you prevent race conditions when updating a row's status inside a DB transaction in Django?",
                ["Use .values()", "Use .select_for_update() inside transaction.atomic()", "Call .refresh_from_db() only", "Disable autocommit globally"],
                1,
                "select_for_update() acquires a row-level lock until the atomic transaction commits.",
            ),
            (
                "Which Django ORM helper performs an atomic SQL increment without loading the row into Python?",
                ["Q()", "F()", "Value()", "OuterRef()"],
                1,
                "F() expressions execute arithmetic directly in the database UPDATE statement.",
            ),
            (
                "What does DRF's `has_object_permission` protect against?",
                ["SQL injection", "Broken object-level access control (IDOR)", "DNS rebinding", "CSRF on GET"],
                1,
                "Object-level permissions verify the caller owns or is allowed to act on a specific record.",
            ),
            (
                "Which setting should NEVER be True in production Django deployments?",
                ["SECURE_SSL_REDIRECT", "DEBUG", "USE_TZ", "CONN_MAX_AGE"],
                1,
                "DEBUG=True exposes tracebacks, settings, and SQL queries on error pages.",
            ),
            (
                "What is the recommended way to load a ManyToMany relationship for a list of 20 jobs without N+1 queries?",
                ["Loop over jobs and call job.skills.all()", "Use prefetch_related('skills')", "Use select_related('skills')", "Use raw SQL inside templates"],
                1,
                "prefetch_related executes one extra query and joins in Python for multi-valued relations.",
            ),
        ],
    },
    {
        "skill_name": "MySQL",
        "slug": "mysql-query-optimization",
        "title": "MySQL & SQL Optimization",
        "description": "Indexes, composite leftmost prefix rule, EXPLAIN plans, ACID transactions, and utf8mb4.",
        "difficulty": SkillAssessment.Difficulty.INTERMEDIATE,
        "duration_minutes": 8,
        "pass_percentage": 67,
        "questions": [
            (
                "For a composite index `(status, published_at)`, which WHERE clause uses the index efficiently?",
                ["WHERE published_at > '2026-01-01'", "WHERE status = 'published' AND published_at > '2026-01-01'", "WHERE LOWER(status) = 'published'", "WHERE status LIKE '%pub'"],
                1,
                "MySQL B-Tree composite indexes follow the leftmost prefix rule.",
            ),
            (
                "Which MySQL command shows how the optimizer plans to execute a SELECT query?",
                ["SHOW TABLES", "EXPLAIN SELECT ...", "DESCRIBE INDEX", "ANALYZE ROW"],
                1,
                "EXPLAIN reveals index usage, join types, and estimated rows scanned.",
            ),
            (
                "Which character set supports full Unicode including emojis in MySQL 8?",
                ["latin1", "ascii", "utf8mb3", "utf8mb4"],
                3,
                "utf8mb4 stores up to 4 bytes per character, supporting full Unicode.",
            ),
            (
                "Which constraint guarantees a candidate cannot apply twice to the same job at the DB layer?",
                ["INDEX(job_id, candidate_id)", "UNIQUE(job_id, candidate_id)", "CHECK(job_id != candidate_id)", "FOREIGN KEY(job_id)"],
                1,
                "A composite UNIQUE constraint enforces uniqueness atomically even under concurrent requests.",
            ),
            (
                "What does InnoDB's MVCC allow during concurrent reads and writes?",
                ["Readers do not block writers and writers do not block readers", "Only one table read at a time", "Automatic schema backups", "Zero disk usage"],
                0,
                "Multi-Version Concurrency Control provides consistent snapshots without locking regular SELECTs.",
            ),
            (
                "Which index type enables natural-language keyword relevance scoring in MySQL 8?",
                ["HASH", "SPATIAL", "FULLTEXT", "UNIQUE"],
                2,
                "FULLTEXT indexes power MATCH(...) AGAINST(...) relevance queries.",
            ),
        ],
    },
    {
        "skill_name": "JavaScript",
        "slug": "javascript-modern-web",
        "title": "Modern JavaScript (ES Modules)",
        "description": "Event loop, promises, AbortController, DOM security (XSS prevention), and closures.",
        "difficulty": SkillAssessment.Difficulty.BEGINNER,
        "duration_minutes": 7,
        "pass_percentage": 67,
        "questions": [
            (
                "Which DOM property safely inserts untrusted plain text without executing embedded HTML/scripts?",
                ["innerHTML", "outerHTML", "textContent", "document.write()"],
                2,
                "textContent treats the value strictly as text, preventing DOM-based XSS.",
            ),
            (
                "Which Web API cancels an in-flight `fetch()` request when a user types a new search query?",
                ["Promise.all", "AbortController", "localStorage", "MutationObserver"],
                1,
                "Passing controller.signal to fetch lets you abort stale requests cleanly.",
            ),
            (
                "What is a JavaScript closure?",
                [
                    "A syntax error when braces do not match",
                    "A function that retains access to variables from its outer lexical scope",
                    "A method that freezes the DOM",
                    "A built-in garbage collector",
                ],
                1,
                "Closures preserve outer lexical bindings even after the outer function returns.",
            ),
            (
                "Which queue runs first after the current synchronous call stack finishes?",
                ["setTimeout macrotask queue", "Microtask queue (Promise.then)", "requestAnimationFrame", "Disk I/O queue"],
                1,
                "All queued microtasks drain before the next macrotask executes.",
            ),
            (
                "What does `Array.prototype.map()` return?",
                ["The same mutated array", "A brand new array of transformed elements", "A boolean", "The first matching element"],
                1,
                "map() is non-mutating and returns a new array of equal length.",
            ),
            (
                "Why do we debounce search input events by ~300ms?",
                ["To reduce unnecessary API calls on every keystroke", "To bypass CORS", "To disable keyboard navigation", "To encrypt query strings"],
                0,
                "Debouncing waits until typing pauses before sending the network request.",
            ),
        ],
    },
    {
        "skill_name": "Docker",
        "slug": "docker-cloud-basics",
        "title": "Docker & Deployment Basics",
        "description": "Multi-stage builds, non-root containers, healthchecks, volumes, and 12-factor config.",
        "difficulty": SkillAssessment.Difficulty.BEGINNER,
        "duration_minutes": 7,
        "pass_percentage": 67,
        "questions": [
            (
                "What is the main advantage of a multi-stage Dockerfile build?",
                [
                    "It keeps build tools out of the final runtime image, shrinking size and attack surface",
                    "It disables networking",
                    "It stores secrets inside layers safely",
                    "It skips running tests",
                ],
                0,
                "Only compiled artifacts or installed runtime packages are copied into the final stage.",
            ),
            (
                "Why should production containers run as a non-root USER?",
                ["Docker requires it to start", "To limit blast radius if the application process is compromised", "To speed up Python imports", "To expose port 80"],
                1,
                "Running as non-root enforces least privilege inside the container.",
            ),
            (
                "Where should database passwords and API keys be provided to a Docker container?",
                ["Hardcoded in Dockerfile ENV lines", "Committed in settings.py", "Injected at runtime via environment/secrets manager", "Placed in a public static folder"],
                2,
                "Secrets must never be baked into images or committed to source control.",
            ),
            (
                "What does `depends_on` with `condition: service_healthy` do in docker-compose?",
                ["Starts the app only after the dependency passes its healthcheck", "Automatically writes migrations", "Replicates the DB across regions", "Clears Docker cache"],
                0,
                "It prevents race conditions where the API boots before MySQL or Redis accepts connections.",
            ),
            (
                "What is the purpose of a `.dockerignore` file?",
                ["List stopped containers", "Exclude files like .git, .venv, and .env from build context", "Configure Nginx gzip", "Define container CPU limits"],
                1,
                "Excluding unnecessary and sensitive files speeds builds and avoids leaking secrets into context.",
            ),
            (
                "Which command streams live logs for a compose service named `api`?",
                ["docker compose ps api", "docker compose logs -f api", "docker compose build api", "docker compose rm api"],
                1,
                "`logs -f` follows stdout/stderr output in real time.",
            ),
        ],
    },
]


def seed_assessments_and_interviews(stdout=None) -> None:
    """Idempotently seed skill assessments, 1 sample badge, and 1 sample interview."""
    for entry in ASSESSMENTS_DATA:
        skill, _ = Skill.objects.get_or_create(name=entry["skill_name"])
        assessment, _ = SkillAssessment.objects.update_or_create(
            slug=entry["slug"],
            defaults={
                "skill": skill,
                "title": entry["title"],
                "description": entry["description"],
                "difficulty": entry["difficulty"],
                "duration_minutes": entry["duration_minutes"],
                "pass_percentage": entry["pass_percentage"],
                "is_active": True,
                "is_deleted": False,
            },
        )
        for idx, (prompt, options, correct_idx, explanation) in enumerate(entry["questions"], start=1):
            AssessmentQuestion.objects.update_or_create(
                assessment=assessment,
                display_order=idx,
                defaults={
                    "prompt": prompt,
                    "options": options,
                    "correct_index": correct_idx,
                    "explanation": explanation,
                },
            )

    # Seed 1 verified badge for demo job seeker so UI showcases verified pills immediately
    seeker = User.objects.filter(email="aarav.sharma@hirehub.demo").first()
    python_assmt = SkillAssessment.objects.select_related("skill").filter(slug="python-backend-engineering").first()
    if seeker and python_assmt:
        VerifiedSkillBadge.objects.get_or_create(
            user=seeker,
            skill=python_assmt.skill,
            defaults={"assessment": python_assmt, "best_score_pct": 83},
        )

    # Seed 1 upcoming interview for demo job seeker + recruiter
    recruiter = User.objects.filter(email="priya.hr@hirehub.demo").first()
    if seeker:
        app = (
            Application.objects.select_related("job")
            .filter(candidate=seeker)
            .exclude(status__in=[Application.Status.REJECTED, Application.Status.WITHDRAWN])
            .order_by("-created_at")
            .first()
        )
        if app and not Interview.objects.filter(application=app).exists():
            Interview.objects.create(
                application=app,
                scheduled_by=recruiter,
                round_title="Technical Round 1 — System & API Design",
                interview_type=Interview.InterviewType.VIDEO,
                scheduled_at=timezone.now() + timedelta(days=2, hours=3),
                duration_minutes=45,
                meeting_link="https://meet.google.com/ralt-demo-round",
                interviewer_names="Priya Nair, Engineering Lead",
                notes="Please keep a local editor ready for a short Python/Django API walkthrough.",
                status=Interview.Status.SCHEDULED,
                candidate_response=Interview.CandidateResponse.PENDING,
            )

    if stdout:
        stdout.write(
            f"Assessments ready: {SkillAssessment.objects.count()} quizzes, "
            f"{AssessmentQuestion.objects.count()} questions, "
            f"{VerifiedSkillBadge.objects.count()} badges, "
            f"{Interview.objects.count()} interviews."
        )
