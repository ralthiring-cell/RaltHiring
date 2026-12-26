# HireHub — Architecture, ER Model, Folder Tree & Index Strategy

> **Assumption**: HireHub is created inside `hirehub/` at the repository root so the existing `Ralt/` reference project remains completely untouched.

---

## 1. High-Level Architecture

```mermaid
flowchart LR
    subgraph Clients["Frontend (Vanilla ES Modules, no frameworks)"]
        JS["Job Seeker Portal\n/user/*"]
        AD["Admin / Recruiter Panel\n/admin/*"]
    end

    subgraph Edge["Edge / Reverse Proxy"]
        NG["Nginx\n(gzip, static cache, TLS, CSP)"]
    end

    subgraph Backend["Django 5 + DRF (Gunicorn)"]
        API["Thin Views / ViewSets\n+ OpenAPI (drf-spectacular)"]
        SVC["Services Layer\n(business rules, transactions)"]
        SEL["Selectors / Repositories\n(read queries, select_related)"]
        MOD["Models (MySQL 8 utf8mb4)"]
        API --> SVC --> MOD
        API --> SEL --> MOD
    end

    subgraph Async["Async & Caching"]
        RD["Redis\n(facets cache, meta, throttle, broker)"]
        CW["Celery Worker\n(emails, resume parse, alerts, exports)"]
        CB["Celery Beat\n(job expiry, daily digests, KPI rollup)"]
    end

    subgraph Data["Persistence"]
        DB["MySQL 8 (utf8mb4)\nFULLTEXT + composite indexes"]
        ST["Private Resume Storage\n(signed URLs only)"]
    end

    JS --> NG
    AD --> NG
    NG --> API
    SEL --> RD
    SVC --> CW
    CB --> CW
    CW --> RD
    CW --> DB
    MOD --> DB
    SVC --> ST
```

### Layer Discipline (Non-Negotiable)
- **views**: HTTP concerns only (parse/validate input serializer, call service/selector, format envelope response). Zero business logic or raw ORM queries.
- **services**: Write/mutate operations, `@transaction.atomic`, permission assertions, audit logging, cache invalidation, Celery task enqueue (`transaction.on_commit`).
- **selectors**: Read-only queries, optimized with `select_related`, `prefetch_related`, `only`/`defer`, pagination.
- **models**: Schema, DB-level constraints (`UniqueConstraint`, `CheckConstraint`), indexes, `clean()` invariants.

### Standard Response Envelope
- Success:
  ```json
  { "success": true, "data": {}, "meta": { "page": 1, "page_size": 12, "total": 40, "total_pages": 4 } }
  ```
- Error:
  ```json
  { "success": false, "error": { "code": "VALIDATION_ERROR", "message": "Invalid input.", "details": [{ "field": "salary_max_lpa", "message": "Must be >= salary_min_lpa." }] } }
  ```

---

## 2. Target Folder Tree

```text
hirehub/
├── .env.example
├── .github/workflows/ci.yml                # Phase 10
├── Dockerfile                              # Phase 10
├── docker-compose.yml                      # Phase 10
├── deploy/
│   ├── nginx/hirehub.conf                  # Phase 10
│   ├── gunicorn/gunicorn.conf.py           # Phase 10
│   └── scripts/backup_mysql.sh             # Phase 10
├── docs/
│   ├── architecture.md                     # Phase 1 (this file)
│   └── openapi-contract.yaml               # Phase 1 (API-first contract)
├── backend/
│   ├── manage.py
│   ├── pyproject.toml
│   ├── requirements.txt
│   ├── requirements-dev.txt
│   ├── hirehub/
│   │   ├── __init__.py
│   │   ├── celery.py
│   │   ├── urls.py
│   │   ├── wsgi.py
│   │   ├── asgi.py
│   │   └── settings/{base,dev,prod,test}.py
│   ├── core/                               # Base models, masters, articles, settings, AuditLog
│   ├── accounts/                           # Custom User, RBAC, sessions, OTP/reset tokens
│   ├── profiles/                           # JobSeekerProfile, Resume, Skills, Education, Experience
│   ├── companies/                          # Company, RecruiterProfile, CompanyReview
│   ├── jobs/                               # Job, ScreeningQuestion, SavedJob, JobAlert, SearchHistory, seed_data
│   ├── applications/                       # Application, ScreeningAnswer, StatusHistory, RecruiterNote
│   ├── notifications/                      # Notification, EmailLog, JobAlertDelivery
│   ├── analytics/                          # DailyMetricSnapshot, JobViewEvent, PopularSearchStat
│   └── tests/                              # Phase 10 (pytest + factory_boy)
└── frontend/                               # Phases 7–9
    ├── user/
    ├── admin/
    └── assets/{css,js,img}/
```

---

## 3. Entity-Relationship Model

```mermaid
erDiagram
    User ||--o| JobSeekerProfile : "has (job_seeker)"
    User ||--o| RecruiterProfile : "has (recruiter)"
    User ||--o{ UserSession : "owns"
    User ||--o{ OneTimeToken : "receives"
    User ||--o{ Notification : "receives"
    User ||--o{ SavedJob : "saves"
    User ||--o{ JobAlert : "configures"
    User ||--o{ AuditLog : "actor"

    JobSeekerProfile ||--o{ Resume : "uploads"
    JobSeekerProfile ||--o{ CandidateSkill : "lists"
    JobSeekerProfile ||--o{ Education : "has"
    JobSeekerProfile ||--o{ WorkExperience : "has"

    Company ||--o{ RecruiterProfile : "employs"
    Company ||--o{ Job : "posts"
    Company ||--o{ CompanyReview : "receives"

    Industry ||--o{ Company : "classifies"
    Industry ||--o{ Job : "classifies"
    Department ||--o{ Job : "categorizes"
    Location ||--o{ Job : "hosts"
    Location ||--o{ Company : "HQ"
    Location ||--o{ JobSeekerProfile : "resides"
    EducationLevel ||--o{ Job : "requires"
    Skill ||--o{ CandidateSkill : "referenced"
    Skill ||--o{ JobSkill : "required"

    Job ||--o{ JobSkill : "requires"
    Job ||--o{ ScreeningQuestion : "asks"
    Job ||--o{ Application : "receives"
    Job ||--o{ SavedJob : "bookmarked"
    Job ||--o{ JobViewEvent : "viewed"

    Application ||--o{ ScreeningAnswer : "answers"
    Application ||--o{ ApplicationStatusHistory : "tracks"
    Application ||--o{ RecruiterNote : "annotated"
    Resume ||--o{ Application : "attached"

    JobAlert ||--o{ JobAlertDelivery : "records"
    Job ||--o{ JobAlertDelivery : "matched"
```

### Soft Delete & FK `ON DELETE` Policy
- Core user-facing entities (`User`, `JobSeekerProfile`, `Resume`, `Company`, `CompanyReview`, `Job`, `Application`, `Article`, `JobAlert`, master tables) inherit `SoftDeleteModel` (`is_deleted`, `deleted_at`, `created_at`, `updated_at`).
- Default manager `objects` excludes soft-deleted rows; `all_objects` exposes everything for admin audit, analytics, and recovery.
- Immutable logs (`AuditLog`, `ApplicationStatusHistory`, `EmailLog`, `JobViewEvent`, `JobAlertDelivery`) are append-only (`TimeStampedModel` only — never soft-deleted or updated in normal flows).
- `ON DELETE` rules:
  - Owned child rows (`Education`, `WorkExperience`, `CandidateSkill`, `ScreeningQuestion`, `ScreeningAnswer`, `UserSession`, `JobSkill`) -> `CASCADE`.
  - Financial / legal / historical references (`Application.resume`, `Job.company`, `Application.job`, `Application.candidate`, `Job.industry/department/location/education`) -> `PROTECT` or `SET_NULL` so user/company history is never silently destroyed.

---

## 4. Index Strategy (Every Index & The Query It Serves)

| Table | Index Name / Columns | Type | Query Served |
|---|---|---|---|
| `accounts_user` | `(role, is_active, is_deleted)` | Composite B-tree | Admin user list filtered by role & active/blocked state |
| `accounts_user` | `(email)` | Unique | Login lookup & registration uniqueness check |
| `accounts_user` | `(is_blocked, locked_until)` | Composite B-tree | Lockout sweep & blocked account audit |
| `accounts_user_session` | `(user, is_revoked, expires_at)` | Composite B-tree | Active device/session list & revoke-all |
| `accounts_user_session` | `(refresh_jti)` | Unique | Refresh-token reuse detection in O(log n) |
| `accounts_one_time_token` | `(token_hash)` | Unique | Constant-time lookup for reset/verify/OTP tokens |
| `accounts_one_time_token` | `(user, purpose, is_used, expires_at)` | Composite B-tree | Invalidate prior unused tokens when issuing a new one |
| `core_audit_log` | `(actor, -created_at)` | Composite B-tree | Admin audit log filtered by actor |
| `core_audit_log` | `(entity_type, entity_id, -created_at)` | Composite B-tree | Entity history timeline on detail pages |
| `core_audit_log` | `(action, -created_at)` | Composite B-tree | Security event & action-type filtering |
| `core_article` | `(status, -published_at)` | Composite B-tree | Career advice public feed sorted newest-first |
| `profiles_resume` | `(profile, is_default, is_deleted)` | Composite B-tree | Fetch candidate default resume on Apply modal |
| `companies_company` | `(industry, is_verified, is_deleted)` | Composite B-tree | Company directory & verified filter |
| `companies_company` | `(hq_location, is_deleted)` | Composite B-tree | Filter companies by HQ city |
| `companies_company_review` | `(company, status, -created_at)` | Composite B-tree | Approved company reviews feed & pending moderation queue |
| `jobs_job` | `FULLTEXT(title, description)` (`ft_job_title_desc`) | MySQL FULLTEXT | Keyword search relevance ranking (`MATCH ... AGAINST`) |
| `jobs_job` | `(status, is_deleted, expires_at, -published_at)` | Composite B-tree | Default Browse Jobs feed (published, live, newest-first) |
| `jobs_job` | `(status, is_deleted, location, -published_at)` | Composite B-tree | Location facet & city-filtered job listings |
| `jobs_job` | `(status, is_deleted, industry, -published_at)` | Composite B-tree | Industry sidebar facet & filtered browse |
| `jobs_job` | `(status, is_deleted, department, -published_at)` | Composite B-tree | Department sidebar facet & filtered browse |
| `jobs_job` | `(status, is_deleted, work_mode, job_type)` | Composite B-tree | Work mode & job type facet counts + multi-select filter |
| `jobs_job` | `(status, is_deleted, experience_min, experience_max)` | Composite B-tree | Experience slider / exact-years match filter |
| `jobs_job` | `(status, is_deleted, salary_max_lpa, salary_min_lpa)` | Composite B-tree | Salary range filter & sort-by-salary |
| `jobs_job` | `(company, status, is_deleted, -published_at)` | Composite B-tree | Recruiter scoped job list & company detail open jobs |
| `jobs_job` | `(is_featured, is_urgent, status, -published_at)` | Composite B-tree | Featured/spotlight & urgent jobs homepage strip |
| `jobs_job` | `(status, expires_at)` | Composite B-tree | Celery Beat auto-expire scan |
| `jobs_job_skill` | `(skill, job)` | Composite B-tree | Skill filter (`skills[]=...`) and similar-jobs skill overlap |
| `jobs_saved_job` | `(user, -created_at)` | Composite B-tree | Saved Jobs page ordered newest-first |
| `jobs_job_alert` | `(is_active, frequency, is_deleted)` | Composite B-tree | Instant / daily digest matching task |
| `applications_application` | `UNIQUE(job, candidate)` | Unique | DB-level duplicate-apply prevention |
| `applications_application` | `(candidate, status, -created_at)` | Composite B-tree | Candidate "My Applications" list + status filter |
| `applications_application` | `(job, status, -created_at)` | Composite B-tree | Recruiter Kanban pipeline & applicant list per job |
| `applications_status_history` | `(application, -created_at)` | Composite B-tree | Status timeline on application detail |
| `notifications_notification` | `(user, is_read, -created_at)` | Composite B-tree | Navbar unread badge count + notification dropdown |
| `notifications_alert_delivery` | `UNIQUE(alert, job)` | Unique | Guarantees an alert never emails the same job twice |
| `analytics_daily_metric` | `(metric_date, scope, company)` | Unique | Fast dashboard KPI & time-series range queries |
| `analytics_job_view_event` | `(job, -created_at)` | Composite B-tree | Job view analytics & trending calculation |
| `analytics_popular_search` | `(-search_count, -last_searched_at)` | Composite B-tree | Top popular search chips below search bar |

### Constraints Enforced at DB Level (`CheckConstraint` / `UniqueConstraint`)
- `Job`: `salary_max_lpa >= salary_min_lpa` (when both non-null), `experience_max >= experience_min`, `openings >= 1`.
- `JobSeekerProfile`: `expected_ctc_lpa >= 0`, `current_ctc_lpa >= 0`, `profile_completion_pct BETWEEN 0 AND 100`.
- `CompanyReview`: `rating BETWEEN 1 AND 5`, unique `(company, author)`.
- `Application`: unique `(job, candidate)`.
- `SavedJob`: unique `(user, job)`.
- `CandidateSkill`: unique `(profile, skill)`.
- `JobSkill`: unique `(job, skill)`.
- `ScreeningAnswer`: unique `(application, question)`.
- `JobAlertDelivery`: unique `(alert, job)`.
