"""Base settings shared across all RALT Hiring environments.

Environment-specific overrides live in dev.py, prod.py, and test.py.
All secrets MUST come from environment variables via django-environ.
"""

from datetime import timedelta
from pathlib import Path

import environ

# hirehub/backend/
BASE_DIR = Path(__file__).resolve().parent.parent.parent
# hirehub/
PROJECT_ROOT = BASE_DIR.parent

env = environ.Env(
    DEBUG=(bool, False),
    ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    CSRF_TRUSTED_ORIGINS=(list, []),
    CORS_ALLOWED_ORIGINS=(list, []),
    DB_ENGINE=(str, "django.db.backends.mysql"),
    DB_NAME=(str, "hirehub_db"),
    DB_USER=(str, "hirehub_user"),
    DB_PASSWORD=(str, ""),
    DB_HOST=(str, "127.0.0.1"),
    DB_PORT=(int, 3306),
    DB_CONN_MAX_AGE=(int, 60),
    REDIS_URL=(str, "redis://127.0.0.1:6379/0"),
    CELERY_BROKER_URL=(str, "redis://127.0.0.1:6379/1"),
    CELERY_RESULT_BACKEND=(str, "redis://127.0.0.1:6379/2"),
    CELERY_TASK_ALWAYS_EAGER=(bool, False),
    CACHE_TTL_FACETS=(int, 120),
    CACHE_TTL_META=(int, 600),
    CACHE_TTL_POPULAR_SEARCHES=(int, 300),
    JWT_ACCESS_MINUTES=(int, 15),
    JWT_REFRESH_DAYS=(int, 7),
    ACCOUNT_LOCKOUT_THRESHOLD=(int, 5),
    ACCOUNT_LOCKOUT_MINUTES=(int, 30),
    EMAIL_VERIFY_TOKEN_HOURS=(int, 24),
    PASSWORD_RESET_TOKEN_MINUTES=(int, 30),
    OTP_EXPIRY_MINUTES=(int, 5),
    OTP_MAX_ATTEMPTS=(int, 5),
    OTP_RESEND_COOLDOWN_SECONDS=(int, 60),
    SIGNED_URL_EXPIRY_SECONDS=(int, 300),
    MAX_RESUME_SIZE_MB=(int, 5),
    MAX_IMAGE_SIZE_MB=(int, 2),
    SLOW_QUERY_MS=(int, 200),
    LOG_LEVEL=(str, "INFO"),
    FRONTEND_URL=(str, "http://127.0.0.1:8000"),
    SITE_NAME=(str, "RALT Hiring"),
    OTP_PROVIDER=(str, "console"),
    OTP_PROVIDER_API_KEY=(str, ""),
    MSG91_TEMPLATE_ID=(str, ""),
    TWILIO_ACCOUNT_SID=(str, ""),
    TWILIO_AUTH_TOKEN=(str, ""),
    TWILIO_FROM_NUMBER=(str, ""),
    # Storage (S3-compatible)
    AWS_ACCESS_KEY_ID=(str, ""),
    AWS_SECRET_ACCESS_KEY=(str, ""),
    AWS_STORAGE_BUCKET_NAME=(str, ""),
    AWS_PRIVATE_BUCKET_NAME=(str, ""),
    AWS_S3_REGION_NAME=(str, "ap-south-1"),
    AWS_S3_ENDPOINT_URL=(str, ""),
    AWS_PUBLIC_CDN_DOMAIN=(str, ""),
    # EmailService v2
    EMAIL_PROVIDER=(str, "console"),
    SENDGRID_API_KEY=(str, ""),
    BREVO_API_KEY=(str, ""),
    EMAIL_WEBHOOK_SECRET=(str, ""),
    # Observability
    SENTRY_DSN=(str, ""),
    SENTRY_TRACES_SAMPLE_RATE=(float, 0.1),
    PROMETHEUS_METRICS_TOKEN=(str, ""),
    ENVIRONMENT=(str, "development"),
    # DPDP Privacy & Retention
    ACCOUNT_DELETE_GRACE_DAYS=(int, 14),
    DATA_RETENTION_INACTIVE_DAYS=(int, 730),
    # Feature Flags
    FEATURE_S3_STORAGE=(bool, False),
    FEATURE_EMAIL_V2=(bool, True),
    FEATURE_SMS_OTP=(bool, True),
    FEATURE_OBSERVABILITY=(bool, True),
    FEATURE_DPDP_PRIVACY=(bool, True),
    FEATURE_SEO=(bool, True),
    FEATURE_JOB_MODERATION=(bool, True),
    FEATURE_RISK_SCORING=(bool, True),
    FEATURE_REPORTS=(bool, True),
    FEATURE_COMPANY_KYC=(bool, True),
    FEATURE_CANDIDATE_PROTECTION=(bool, True),
    RISK_HOLD_THRESHOLD=(int, 60),
    REPORT_AUTO_HIDE_THRESHOLD=(int, 3),
    RECRUITER_DAILY_PROFILE_VIEW_CAP=(int, 50),
    MODERATION_SLA_HOURS=(int, 24),
    JOB_VELOCITY_DAILY_LIMIT=(int, 15),
)

env_file = PROJECT_ROOT / ".env"
if env_file.exists():
    environ.Env.read_env(str(env_file))

SECRET_KEY = env("SECRET_KEY", default="")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env("CSRF_TRUSTED_ORIGINS")
CORS_ALLOWED_ORIGINS = env("CORS_ALLOWED_ORIGINS")
CORS_ALLOW_CREDENTIALS = True

SITE_NAME = env("SITE_NAME")
FRONTEND_URL = env("FRONTEND_URL").rstrip("/")

# Application definition
DJANGO_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
]

THIRD_PARTY_APPS = [
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "corsheaders",
    "drf_spectacular",
]

LOCAL_APPS = [
    "core.apps.CoreConfig",
    "accounts.apps.AccountsConfig",
    "profiles.apps.ProfilesConfig",
    "companies.apps.CompaniesConfig",
    "jobs.apps.JobsConfig",
    "applications.apps.ApplicationsConfig",
    "notifications.apps.NotificationsConfig",
    "analytics.apps.AnalyticsConfig",
    "moderation.apps.ModerationConfig",
]

INSTALLED_APPS = DJANGO_APPS + THIRD_PARTY_APPS + LOCAL_APPS

MIDDLEWARE = [
    "core.middleware.RequestIDMiddleware",
    "core.metrics.MetricsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "core.middleware.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "core.middleware.SlowQueryLoggingMiddleware",
]

ROOT_URLCONF = "hirehub.urls"
WSGI_APPLICATION = "hirehub.wsgi.application"
ASGI_APPLICATION = "hirehub.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# Custom User model
AUTH_USER_MODEL = "accounts.User"

# Password hashing: Argon2 primary with PBKDF2 fallback
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
]

# Password policy
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# Database: MySQL 8 with utf8mb4 and strict transactional SQL mode
DATABASES = {
    "default": {
        "ENGINE": env("DB_ENGINE"),
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST"),
        "PORT": env("DB_PORT"),
        "CONN_MAX_AGE": env("DB_CONN_MAX_AGE"),
        "CONN_HEALTH_CHECKS": True,
        "OPTIONS": {
            "charset": "utf8mb4",
            "use_unicode": True,
            "init_command": (
                "SET sql_mode='STRICT_TRANS_TABLES,NO_ZERO_IN_DATE,NO_ZERO_DATE,"
                "ERROR_FOR_DIVISION_BY_ZERO,NO_ENGINE_SUBSTITUTION'"
            ),
        },
    }
}

# Internationalization & Timezone (India-focused portal; UTC stored in DB)
LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

# Static & Media files
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = []

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / env("MEDIA_ROOT", default="media")

# Private storage (resumes — NEVER mounted at a public URL)
PRIVATE_MEDIA_ROOT = BASE_DIR / env("PRIVATE_MEDIA_ROOT", default="private_media")
SIGNED_URL_EXPIRY_SECONDS = env("SIGNED_URL_EXPIRY_SECONDS")
MAX_RESUME_SIZE_MB = env("MAX_RESUME_SIZE_MB")
MAX_IMAGE_SIZE_MB = env("MAX_IMAGE_SIZE_MB")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Caching (Redis)
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": env("REDIS_URL"),
        "KEY_PREFIX": "hirehub",
        "TIMEOUT": env("CACHE_TTL_FACETS"),
    }
}
CACHE_TTL_FACETS = env("CACHE_TTL_FACETS")
CACHE_TTL_META = env("CACHE_TTL_META")
CACHE_TTL_POPULAR_SEARCHES = env("CACHE_TTL_POPULAR_SEARCHES")

# Celery
CELERY_BROKER_URL = env("CELERY_BROKER_URL")
CELERY_RESULT_BACKEND = env("CELERY_RESULT_BACKEND")
CELERY_ACCEPT_CONTENT = ["json"]
CELERY_TASK_SERIALIZER = "json"
CELERY_RESULT_SERIALIZER = "json"
CELERY_TIMEZONE = "UTC"
from celery.schedules import crontab

CELERY_TASK_ALWAYS_EAGER = env("CELERY_TASK_ALWAYS_EAGER")
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 240
CELERY_BEAT_SCHEDULE = {
    "expire-stale-jobs-hourly": {
        "task": "jobs.expire_stale_jobs_task",
        "schedule": crontab(minute=0),
    },
    "send-daily-job-alert-digests": {
        "task": "jobs.send_daily_job_alert_digests_task",
        "schedule": crontab(hour=3, minute=30),  # 09:00 IST
    },
    "dpdp-data-retention-daily": {
        "task": "core.run_data_retention_task",
        "schedule": crontab(hour=2, minute=0),  # 07:30 IST
    },
}

# Security Policy Settings
ACCOUNT_LOCKOUT_THRESHOLD = env("ACCOUNT_LOCKOUT_THRESHOLD")
ACCOUNT_LOCKOUT_MINUTES = env("ACCOUNT_LOCKOUT_MINUTES")
EMAIL_VERIFY_TOKEN_HOURS = env("EMAIL_VERIFY_TOKEN_HOURS")
PASSWORD_RESET_TOKEN_MINUTES = env("PASSWORD_RESET_TOKEN_MINUTES")
OTP_EXPIRY_MINUTES = env("OTP_EXPIRY_MINUTES")
OTP_MAX_ATTEMPTS = env("OTP_MAX_ATTEMPTS")
OTP_RESEND_COOLDOWN_SECONDS = env("OTP_RESEND_COOLDOWN_SECONDS")
OTP_PROVIDER = env("OTP_PROVIDER")
OTP_PROVIDER_API_KEY = env("OTP_PROVIDER_API_KEY")
MSG91_TEMPLATE_ID = env("MSG91_TEMPLATE_ID")
TWILIO_ACCOUNT_SID = env("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = env("TWILIO_AUTH_TOKEN")
TWILIO_FROM_NUMBER = env("TWILIO_FROM_NUMBER")
SLOW_QUERY_MS = env("SLOW_QUERY_MS")

# Phase 1 Feature Flags (centralized toggle)
FEATURE_S3_STORAGE = env("FEATURE_S3_STORAGE")
FEATURE_EMAIL_V2 = env("FEATURE_EMAIL_V2")
FEATURE_SMS_OTP = env("FEATURE_SMS_OTP")
FEATURE_OBSERVABILITY = env("FEATURE_OBSERVABILITY")
FEATURE_DPDP_PRIVACY = env("FEATURE_DPDP_PRIVACY")
FEATURE_SEO = env("FEATURE_SEO")
FEATURE_JOB_MODERATION = env("FEATURE_JOB_MODERATION")
FEATURE_RISK_SCORING = env("FEATURE_RISK_SCORING")
FEATURE_REPORTS = env("FEATURE_REPORTS")
FEATURE_COMPANY_KYC = env("FEATURE_COMPANY_KYC")
FEATURE_CANDIDATE_PROTECTION = env("FEATURE_CANDIDATE_PROTECTION")
RISK_HOLD_THRESHOLD = env("RISK_HOLD_THRESHOLD")
REPORT_AUTO_HIDE_THRESHOLD = env("REPORT_AUTO_HIDE_THRESHOLD")
RECRUITER_DAILY_PROFILE_VIEW_CAP = env("RECRUITER_DAILY_PROFILE_VIEW_CAP")
MODERATION_SLA_HOURS = env("MODERATION_SLA_HOURS")
JOB_VELOCITY_DAILY_LIMIT = env("JOB_VELOCITY_DAILY_LIMIT")
FEATURE_FLAGS = {
    "S3_STORAGE": FEATURE_S3_STORAGE,
    "EMAIL_V2": FEATURE_EMAIL_V2,
    "SMS_OTP": FEATURE_SMS_OTP,
    "OBSERVABILITY": FEATURE_OBSERVABILITY,
    "DPDP_PRIVACY": FEATURE_DPDP_PRIVACY,
    "SEO": FEATURE_SEO,
    "JOB_MODERATION": FEATURE_JOB_MODERATION,
    "RISK_SCORING": FEATURE_RISK_SCORING,
    "REPORTS": FEATURE_REPORTS,
    "COMPANY_KYC": FEATURE_COMPANY_KYC,
    "CANDIDATE_PROTECTION": FEATURE_CANDIDATE_PROTECTION,
}

# Storage (S3-compatible)
AWS_ACCESS_KEY_ID = env("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = env("AWS_SECRET_ACCESS_KEY")
AWS_STORAGE_BUCKET_NAME = env("AWS_STORAGE_BUCKET_NAME")
AWS_PRIVATE_BUCKET_NAME = env("AWS_PRIVATE_BUCKET_NAME")
AWS_S3_REGION_NAME = env("AWS_S3_REGION_NAME")
AWS_S3_ENDPOINT_URL = env("AWS_S3_ENDPOINT_URL")
AWS_PUBLIC_CDN_DOMAIN = env("AWS_PUBLIC_CDN_DOMAIN")

# EmailService v2
EMAIL_PROVIDER = env("EMAIL_PROVIDER")
SENDGRID_API_KEY = env("SENDGRID_API_KEY")
BREVO_API_KEY = env("BREVO_API_KEY")
EMAIL_WEBHOOK_SECRET = env("EMAIL_WEBHOOK_SECRET")

# Observability
SENTRY_DSN = env("SENTRY_DSN")
SENTRY_TRACES_SAMPLE_RATE = env("SENTRY_TRACES_SAMPLE_RATE")
PROMETHEUS_METRICS_TOKEN = env("PROMETHEUS_METRICS_TOKEN")
ENVIRONMENT = env("ENVIRONMENT")

# DPDP Privacy & Retention
ACCOUNT_DELETE_GRACE_DAYS = env("ACCOUNT_DELETE_GRACE_DAYS")
DATA_RETENTION_INACTIVE_DAYS = env("DATA_RETENTION_INACTIVE_DAYS")

# Email
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="RALT Hiring <noreply@ralthiring.in>")

# Django REST Framework
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "core.exceptions.custom_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "core.pagination.StandardPageNumberPagination",
    "PAGE_SIZE": 12,
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "120/minute",
        "user": "300/minute",
        "login": "10/minute",
        "register": "5/minute",
        "apply": "20/hour",
        "search": "60/minute",
        "otp": "5/hour",
    },
}

# SimpleJWT: short-lived access tokens + rotating & blacklisted refresh tokens
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env("JWT_ACCESS_MINUTES")),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env("JWT_REFRESH_DAYS")),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# OpenAPI 3 Schema (drf-spectacular)
SPECTACULAR_SETTINGS = {
    "TITLE": "RALT Hiring API",
    "DESCRIPTION": (
        "Production REST API powering the RALT Hiring Naukri-style Job Portal "
        "(Job Seeker portal + Recruiter / Admin panel)."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "SCHEMA_PATH_PREFIX": r"/api/v1",
}

# Baseline Security Headers
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"

# Structured JSON logging with PII masking
LOG_LEVEL = env("LOG_LEVEL")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {
            "()": "core.logging_utils.JSONLogFormatter",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": LOG_LEVEL,
    },
}
