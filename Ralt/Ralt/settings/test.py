"""Test settings for pytest-django."""
import tempfile

from .base import *  # noqa: F401, F403

DEBUG = False
SECRET_KEY = "test-secret-key-not-for-production-use-ralthiring-test-suite"
ALLOWED_HOSTS = ["*"]

# Allow running tests against MySQL when TEST_USE_MYSQL=true, else fast SQLite
if not env.bool("TEST_USE_MYSQL", default=False):  # noqa: F405
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": ":memory:",
        }
    }

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "ralthiring-test-cache",
    }
}

# Use fast PBKDF2 in tests? Wait: keep Argon2 so Argon2 hashing is exercised!
# If tests are slow, Argon2 default parameters are still fast (<50ms per hash).
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
MEDIA_ROOT = Path(tempfile.mkdtemp(prefix="ralthiring_test_media_"))  # noqa: F405

STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
