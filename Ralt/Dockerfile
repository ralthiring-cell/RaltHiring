# =============================================================================
# HireHub API — Multi-stage Production Dockerfile (Non-root)
# =============================================================================
FROM python:3.12-slim AS builder

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential default-libmysqlclient-dev pkg-config libmagic1 \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt .
RUN pip wheel --wheel-dir /wheels -r requirements.txt

# -----------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=hirehub.settings.prod

RUN apt-get update && apt-get install -y --no-install-recommends \
    default-libmysqlclient-dev libmagic1 curl \
    && rm -rf /var/lib/apt/lists/* \
    && addgroup --system appgroup && adduser --system --ingroup appgroup appuser

WORKDIR /app

COPY --from=builder /wheels /wheels
RUN pip install --no-cache-dir --no-index --find-links=/wheels /wheels/* && rm -rf /wheels

COPY --chown=appuser:appgroup backend/ /app/
COPY --chown=appuser:appgroup deploy/gunicorn/gunicorn.conf.py /etc/gunicorn/gunicorn.conf.py

RUN mkdir -p /app/staticfiles /app/media /app/private_media \
    && chown -R appuser:appgroup /app/staticfiles /app/media /app/private_media

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD curl -fsS http://127.0.0.1:8000/api/v1/health/ || exit 1

CMD ["gunicorn", "hirehub.wsgi:application", "-c", "/etc/gunicorn/gunicorn.conf.py"]
