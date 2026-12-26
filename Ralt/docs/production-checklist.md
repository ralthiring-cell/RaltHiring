# Production Readiness Checklist & Environment Matrix

## Environment Matrix

| Setting | Dev | Staging | Prod |
|---|---|---|---|
| `DJANGO_SETTINGS_MODULE` | `hirehub.settings.dev` | `hirehub.settings.prod` | `hirehub.settings.prod` |
| `DEBUG` | `True` | `False` | `False` |
| Database | SQLite or MySQL 8 | MySQL 8 (`utf8mb4`) | MySQL 8 Primary + Read Replica |
| Storage (`FEATURE_S3_STORAGE`) | `False` (local disk) | `True` (staging bucket) | `True` (private + CDN public bucket) |
| Email (`EMAIL_PROVIDER`) | `console` | `brevo` / `sendgrid` sandbox | `ses` / `sendgrid` |
| OTP (`OTP_PROVIDER`) | `console` | `msg91` test template | `msg91` / `twilio` (DLT approved) |
| `SENTRY_DSN` | empty | staging project | prod project |
| `CELERY_TASK_ALWAYS_EAGER` | `True` (local fallback) | `False` | `False` |

## Go-Live Verification Steps
1. Generate a 64-character random `SECRET_KEY` and store in Secrets Manager / `.env` (never in git).
2. Confirm `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS`, and `CSRF_TRUSTED_ORIGINS` list exact HTTPS origins only.
3. Run `python manage.py check --deploy` with zero critical warnings.
4. Confirm HTTPS termination + `Strict-Transport-Security` (`SECURE_HSTS_SECONDS=31536000`).
5. Run `python manage.py migrate_media_to_s3 --dry-run` before switching `FEATURE_S3_STORAGE=True`.
6. Protect `/metrics` via internal network ACL **and** `PROMETHEUS_METRICS_TOKEN`.
7. Import `deploy/monitoring/grafana-dashboard.json` and load `prometheus-alerts.yml`.
8. Configure daily cron / Celery sidecar running `deploy/scripts/backup_to_s3.sh`.
9. Verify `/api/v1/health/`, `/api/v1/ready/`, `/robots.txt`, and `/sitemap.xml`.
10. Test `EMAIL_WEBHOOK_SECRET` HMAC signature verification against bounce/complaint payloads.
