"""Development settings for HireHub."""

from .base import *  # noqa: F403

DEBUG = True
SECRET_KEY = env(  # noqa: F405
    "SECRET_KEY",
    default="dev-only-insecure-secret-key-change-in-env-before-deploying-to-prod",
)
ALLOWED_HOSTS = env("ALLOWED_HOSTS", default=["localhost", "127.0.0.1", "0.0.0.0"])  # noqa: F405,S104

EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
# Allow local sqlite fallback when MySQL credentials aren't configured yet
USE_SQLITE_DEV = env.bool("USE_SQLITE_DEV", default=False)  # noqa: F405
if USE_SQLITE_DEV:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "dev_hirehub.sqlite3",  # noqa: F405
        }
    }

# Allow local redis fallback to LocMemCache when Redis is not running in dev
USE_LOCAL_CACHE = env.bool("USE_LOCAL_CACHE", default=False)  # noqa: F405
if USE_LOCAL_CACHE:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "hirehub-dev",
        }
    }
    CELERY_TASK_ALWAYS_EAGER = True

# Avoid hanging on Redis result backend when running eager tasks locally without Redis
if CELERY_TASK_ALWAYS_EAGER:
    CELERY_TASK_STORE_EAGER_RESULT = False
    CELERY_BROKER_URL = "memory://"
    CELERY_RESULT_BACKEND = "cache+memory://"
