FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=Ralt.settings.prod

WORKDIR /app

# Install system dependencies required by mysqlclient and builds
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    default-libmysqlclient-dev \
    pkg-config \
    curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY . /app/

WORKDIR /app/Ralt

RUN mkdir -p /app/Ralt/media /app/Ralt/staticfiles \
    && SECRET_KEY=build-only-placeholder DJANGO_SETTINGS_MODULE=Ralt.settings.dev \
       DB_ENGINE=django.db.backends.sqlite3 DB_NAME=/tmp/build.sqlite3 \
       python manage.py collectstatic --noinput \
    && rm -f /tmp/build.sqlite3

EXPOSE 8000

CMD ["gunicorn", "Ralt.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "120"]
