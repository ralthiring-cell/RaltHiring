"""WSGI config for HireHub project."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "hirehub.settings.prod")

application = get_wsgi_application()
