#!/usr/bin/env bash
# Zero-downtime deployment script for RALT Hiring Docker Compose stack.
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.yml}"
HEALTH_URL="${HEALTH_URL:-http://127.0.0.1/api/v1/ready/}"

echo "[deploy] 1. Building updated API image..."
docker compose -f "${COMPOSE_FILE}" build api celery beat

echo "[deploy] 2. Running Django system checks..."
docker compose -f "${COMPOSE_FILE}" run --rm api python manage.py check --deploy

echo "[deploy] 3. Applying backward-compatible database migrations..."
docker compose -f "${COMPOSE_FILE}" run --rm api python manage.py migrate --noinput

echo "[deploy] 4. Collecting static assets..."
docker compose -f "${COMPOSE_FILE}" run --rm api python manage.py collectstatic --noinput

echo "[deploy] 5. Rolling restart of API, Celery worker, and Beat..."
docker compose -f "${COMPOSE_FILE}" up -d --no-deps --remove-orphans api celery beat nginx

echo "[deploy] 6. Verifying readiness probe..."
for i in $(seq 1 12); do
  if curl -fsS "${HEALTH_URL}" > /dev/null; then
    echo "[deploy] SUCCESS: ${HEALTH_URL} is healthy."
    exit 0
  fi
  echo "[deploy] Waiting for readiness (${i}/12)..."
  sleep 3
done

echo "[deploy] ERROR: Readiness check failed! Inspect logs: docker compose logs api" >&2
exit 1
