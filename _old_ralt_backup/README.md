# RaltHiring — Production Job Portal Backend

RaltHiring is a Naukri-style job portal built with **Django**, **Django REST Framework**, **MySQL 8 (`utf8mb4`)**, **JWT authentication (`SimpleJWT` with token blacklisting)**, **Redis + Celery**, and **Swagger/OpenAPI (`drf-spectacular`)**, while serving the existing HTML/CSS/JS frontend on `http://127.0.0.1:8000`.

---

## 1. Architecture & Directory Layout

```text
RaltHiring-main/
├── .env.example
├── Dockerfile
├── docker-compose.yml
├── postman_collection.json
├── pytest.ini
├── requirements.txt
├── schema.sql
└── Ralt/
    ├── manage.py
    ├── Ralt/                  # Project config (settings/{base,dev,prod,test}.py, celery.py, urls.py, api_urls.py)
    ├── core/                  # Validators, XSS sanitizer, permissions, throttling, pagination, exception handler
    ├── accounts/              # Custom User (email login), RBAC, JWT, email verify, password reset, lockout, AuditLog
    ├── profiles/              # JobSeekerProfile, skills, education, work experience, secure resume upload
    ├── companies/             # Company, EmployerProfile, CompanyReview, employer dashboard & moderation
    ├── jobs/                  # Categories, skills, jobs (+ MySQL FULLTEXT index), saved jobs, search history, alerts, seed_data
    ├── applications/          # Applications, duplicate/closed protection, status history, ATS endpoints
    ├── notifications/         # In-app notifications, bell unread count, Celery async email & daily digest tasks
    ├── jobportal/             # Existing frontend HTML/CSS/JS templates & page routes
    └── tests/                 # pytest-django test suite
```

---

## 2. Local Setup (MySQL 8 + Virtual Environment)

### Step 1: Create MySQL 8 Database & User

Run inside your MySQL 8 shell (`mysql -u root -p`):

```sql
CREATE DATABASE IF NOT EXISTS ralthiring_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS 'ralthiring_user'@'localhost' IDENTIFIED BY 'StrongMySQLPass!123';
GRANT ALL PRIVILEGES ON ralthiring_db.* TO 'ralthiring_user'@'localhost';
FLUSH PRIVILEGES;
```

> A standalone raw DDL file is also provided at [`schema.sql`](./schema.sql).

### Step 2: Configure Environment

Copy `.env.example` to `.env` and fill in your `SECRET_KEY` and MySQL credentials (`DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST=127.0.0.1`, `DB_PORT=3306`):

```powershell
Copy-Item .env.example .env
```

*(If running locally without Redis installed on Windows, set `CELERY_TASK_ALWAYS_EAGER=True` in `.env` so async email tasks run cleanly in-process during development.)*

### Step 3: Activate Virtual Environment & Install Packages

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### Step 4: Run Migrations & Seed Data

```powershell
python Ralt\manage.py migrate
python Ralt\manage.py seed_data
```

`seed_data` is idempotent and seeds:
- **8 Categories** (`IT & Software`, `Marketing`, `Sales`, `Design`, `Finance`, `Healthcare`, `Education`, `Engineering`)
- **100 Skills**
- **50 Companies**
- **200 Active Jobs** (with featured spotlight jobs)
- **Demo Accounts**:
  - Admin: `admin@ralthiring.com` / `Admin@12345`
  - Employer (Infosys Limited): `priya.nair@infosys-demo.com` / `Employer@123`
  - Job Seeker: `aarav.sharma@example.com` / `Seeker@123`

### Step 5: Run Server & Celery Workers

```powershell
# Terminal 1 — Django Server (Frontend + REST API + Swagger)
python Ralt\manage.py runserver 127.0.0.1:8000

# Terminal 2 — Celery Worker (requires Redis)
celery -A Ralt worker -l info --workdir Ralt

# Terminal 3 — Celery Beat (daily job alerts & job expiration)
celery -A Ralt beat -l info --workdir Ralt
```

---

## 3. Docker Compose Setup (Web + MySQL 8 + Redis + Celery)

```bash
cp .env.example .env
docker compose up --build -d
```

Docker Compose automatically starts `mysql` (8.0 `utf8mb4`), `redis`, `web` (runs migrations, `seed_data`, `collectstatic`, and Gunicorn on port `8000`), `celery`, and `celery_beat`.

---

## 4. Running Tests & API Documentation

- **Run pytest suite**:
  ```powershell
  pytest
  ```
- **Swagger UI**: `http://127.0.0.1:8000/api/docs/`
- **ReDoc**: `http://127.0.0.1:8000/api/redoc/`
- **OpenAPI Schema**: `http://127.0.0.1:8000/api/schema/`
- **Postman Collection**: Import [`postman_collection.json`](./postman_collection.json)

---

## 5. REST API Endpoints Summary (`/api/v1/`)

| Module | Method & Endpoint | Access |
|---|---|---|
| **Auth** | `POST /api/v1/auth/register/`, `POST /api/v1/auth/register/seeker/`, `POST /api/v1/auth/register/employer/` | Public |
| | `POST /api/v1/auth/login/` (email or mobile + remember_me), `POST /api/v1/auth/token/refresh/`, `POST /api/v1/auth/logout/` | Public / Auth |
| | `POST /api/v1/auth/verify-email/` (token or OTP), `POST /api/v1/auth/resend-verification/`, `GET /api/v1/auth/check-email/?email=` | Public |
| | `POST /api/v1/auth/forgot-password/`, `POST /api/v1/auth/reset-password/`, `POST /api/v1/auth/change-password/` | Public / Auth |
| | `POST /api/v1/auth/google/`, `GET/PATCH /api/v1/auth/me/`, `GET /api/v1/auth/verified-status/` | Public / Auth |
| **Profile** | `GET/PATCH /api/v1/profiles/me/`, `PUT /api/v1/profiles/me/skills/` | Job Seeker |
| | `GET/POST /api/v1/profiles/me/education/`, `PATCH/DELETE /api/v1/profiles/me/education/{id}/` | Job Seeker |
| | `GET/POST /api/v1/profiles/me/experience/`, `PATCH/DELETE /api/v1/profiles/me/experience/{id}/` | Job Seeker |
| | `GET/POST /api/v1/profiles/me/resumes/`, `POST .../set-primary/`, `GET .../download/`, `DELETE .../{id}/` | Job Seeker |
| **Jobs & Search** | `GET /api/v1/jobs/` (filters: `q`, `loc`, `exp`, `category`, `sal`, `job_type`, `work_mode`, `posted_within`, `company`, `sort`) | Public |
| | `POST /api/v1/jobs/`, `PATCH/DELETE /api/v1/jobs/{id}/`, `POST /api/v1/jobs/{id}/close/` | Employer Owner |
| | `GET /api/v1/jobs/featured/`, `GET /api/v1/jobs/{id}/similar/`, `GET /api/v1/jobs/popular-searches/`, `GET /api/v1/jobs/suggestions/` | Public |
| **Categories & Saved** | `GET /api/v1/categories/`, `GET /api/v1/skills/`, `GET /api/v1/stats/platform/` | Public |
| | `GET /api/v1/saved-jobs/`, `POST/DELETE /api/v1/saved-jobs/{job_id}/`, `POST /api/v1/jobs/{id}/toggle-save/` | Job Seeker |
| **Applications** | `POST /api/v1/jobs/{id}/apply/`, `POST /api/v1/applications/apply/`, `GET /api/v1/applications/my/` | Job Seeker |
| | `GET /api/v1/applications/{id}/`, `GET /api/v1/applications/{id}/resume/download/` | Participant |
| | `POST /api/v1/applications/{id}/withdraw/` | Applicant |
| | `PATCH /api/v1/applications/{id}/status/` | Employer Owner |
| **Companies & Employer** | `GET /api/v1/companies/`, `GET /api/v1/companies/{id}/`, `GET /api/v1/companies/{id}/jobs/`, `GET/POST /api/v1/companies/{id}/reviews/` | Public / Seeker |
| | `GET /api/v1/employer/dashboard/`, `GET/PATCH /api/v1/employer/company/`, `GET /api/v1/employer/jobs/`, `GET /api/v1/employer/applicants/` | Employer |
| **Notifications & Alerts** | `GET /api/v1/notifications/`, `GET /api/v1/notifications/unread-count/`, `PATCH /api/v1/notifications/{id}/read/`, `POST /api/v1/notifications/mark-all-read/` | Authenticated |
| | `GET/POST /api/v1/job-alerts/`, `PATCH/DELETE /api/v1/job-alerts/{id}/` | Job Seeker |
| **Admin** | `GET /api/v1/admin/stats/`, `GET/PATCH/DELETE /api/v1/admin/users/`, `POST /api/v1/admin/companies/{id}/approve|ban/`, `PATCH /api/v1/admin/jobs/{id}/moderate/` | Admin |


---

## 6. Sample Auth `curl` Commands

```bash
# 1. Sign Up (Job Seeker)
curl -X POST http://127.0.0.1:8000/api/v1/auth/register/ \
  -H "Content-Type: application/json" \
  -d '{
    "full_name": "Ananya Iyer",
    "email": "ananya.iyer@example.com",
    "mobile": "9876543210",
    "password": "Strong@Password1",
    "confirm_password": "Strong@Password1",
    "role": "job_seeker",
    "experience_level": "experienced",
    "terms_accepted": true
  }'

# 2. Check Email Availability
curl "http://127.0.0.1:8000/api/v1/auth/check-email/?email=ananya.iyer@example.com"

# 3. Login (Email or Mobile + Remember Me)
curl -X POST http://127.0.0.1:8000/api/v1/auth/login/ \
  -H "Content-Type: application/json" \
  -d '{"identifier": "aarav.sharma@example.com", "password": "Seeker@123", "remember_me": true}'

# 4. Get Current User
curl http://127.0.0.1:8000/api/v1/auth/me/ \
  -H "Authorization: Bearer <ACCESS_TOKEN>"

# 5. Logout (Blacklist Refresh Token)
curl -X POST http://127.0.0.1:8000/api/v1/auth/logout/ \
  -H "Authorization: Bearer <ACCESS_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"refresh": "<REFRESH_TOKEN>"}'
```
