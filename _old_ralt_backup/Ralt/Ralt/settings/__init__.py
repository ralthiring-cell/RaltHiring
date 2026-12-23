"""Select settings module based on DJANGO_ENV when Ralt.settings is imported."""
import os

_env = os.environ.get("DJANGO_ENV", "dev").lower()
if _env == "prod":
    from .prod import *  # noqa: F401, F403
elif _env == "test":
    from .test import *  # noqa: F401, F403
else:
    from .dev import *  # noqa: F401, F403
