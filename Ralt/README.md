# RALT Hiring — Production Naukri-Style Job Portal

Complete two-sided job portal (**Job Seeker Portal** + **Admin / Recruiter Panel**) powered by a hardened Django 5 + DRF REST API, MySQL 8 (`utf8mb4`), Redis + Celery, OpenAPI 3 (`drf-spectacular`), and a pure Vanilla JS ES-module frontend.

---

## One-Command Startup (Docker Compose)

```bash
cd Ralt
cp .env.example .env
# Edit .env with strong SECRET_KEY, DB_PASSWORD, and MYSQL_ROOT_PASSWORD
docker compose up --build -d
docker compose exec api python manage.py seed_data
```

Open:
- **Job Seeker Portal:** `http://localhost/user/index.html`
- **Browse Jobs:** `http://localhost/user/jobs.html`
- **Admin / Recruiter Panel:** `http://localhost/admin/login.html`
- **Swagger UI:** `http://localhost/api/docs/`
- **Readiness Probe:** `http://localhost/api/v1/ready/`

---

## Local Development (Windows PowerShell, No Docker Needed)

```powershell
# Terminal 1 — API Server (SQLite + local cache quick mode)
cd Ralt\backend
$env:DJANGO_SETTINGS_MODULE = "hirehub.settings.dev"
$env:USE_SQLITE_DEV = "True"
$env:USE_LOCAL_CACHE = "True"
..\..\.venv\Scripts\python.exe manage.py migrate
..\..\.venv\Scripts\python.exe manage.py seed_data
..\..\.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000

# Terminal 2 — Vanilla JS Frontend
cd Ralt\frontend
..\..\.venv\Scripts\python.exe -m http.server 5500
```

Demo accounts (default password `RALT Hiring@2026!`):
- Job Seeker: `aarav.sharma@hirehub.demo`
- Recruiter (ZohoLabs India): `priya.hr@hirehub.demo`
- Moderator: `mod.kavya@hirehub.demo`
- Super Admin: `admin@hirehub.demo`

---

## Testing & Quality Gates

```powershell
cd Ralt\backend
$env:DJANGO_SETTINGS_MODULE = "hirehub.settings.test"
..\..\.venv\Scripts\python.exe manage.py check
..\..\.venv\Scripts\python.exe -m pytest -v
```

CI workflow (`.github/workflows/ci.yml`) runs: `ruff` + `black` → `mypy` → `manage.py check` + migration drift check → `pytest --cov-fail-under=85` → `bandit` + `pip-audit` → Docker build.

---

## Architecture & Docs
- Architecture, ER diagram, folder tree & index-to-query table: [`docs/architecture.md`](docs/architecture.md)
- OpenAPI 3.1 API-first contract: [`docs/openapi-contract.yaml`](docs/openapi-contract.yaml)

---

## Production Security Checklist
- [x] Secrets exclusively via environment variables (`django-environ`); `prod.py` fails closed if `SECRET_KEY < 32` chars or `ALLOWED_HOSTS` empty
- [x] Argon2 password hashing + min 8 chars / letter+number / common-password check
- [x] Account lockout after repeated failures + refresh-token rotation + family-wide **reuse detection**
- [x] Strict RBAC + company-scoped recruiter tenant isolation (querysets + permissions)
- [x] Private resume storage (`base_url=None`, blocked in Nginx) served only via short-lived signed tokens
- [x] Magic-byte validation + size limits + pluggable virus-scan hook (wire ClamAV in prod)
- [x] HTML XSS allow-list sanitization (`nh3`/`bleach`) server-side + zero untrusted `innerHTML` client-side
- [x] Strict unknown-field rejection (`StrictSerializerMixin`) & parameterized SQL everywhere
- [x] CSV formula-injection neutralization on exports
- [x] OWASP security headers, CSP in Nginx, HSTS/Secure cookies in prod, `X-Request-ID`, PII-masked JSON logging, immutable `AuditLog`

---

## Deployment & Backups
- Terminate TLS at your load balancer / certbot-managed Nginx and keep `SECURE_SSL_REDIRECT=True`.
- Run MySQL daily backups via cron:
  ```bash
  DB_PASSWORD='...' ./deploy/scripts/backup_mysql.sh
  ```
- Restore from backup:
  ```bash
  DB_PASSWORD='...' ./deploy/scripts/restore_mysql.sh ./backups/hirehub_db_YYYYMMDD_HHMMSS.sql.gz
  ```
- Replace `ConsoleOTPProvider` with live SMS gateway credentials (`OTP_PROVIDER=msg91`, `OTP_PROVIDER_API_KEY=...`) and wire ClamAV (`clamd`) into `profiles/services.py:run_virus_scan_hook()`.
