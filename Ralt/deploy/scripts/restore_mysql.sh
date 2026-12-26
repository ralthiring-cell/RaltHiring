#!/usr/bin/env bash
# HireHub MySQL 8 restore script from a .sql.gz backup archive.
set -euo pipefail

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <path-to-backup.sql.gz>" >&2
  exit 1
fi

BACKUP_FILE="$1"
DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3306}"
DB_NAME="${DB_NAME:-hirehub_db}"
DB_USER="${DB_USER:-hirehub_user}"

if [[ ! -f "${BACKUP_FILE}" ]]; then
  echo "ERROR: Backup file not found: ${BACKUP_FILE}" >&2
  exit 1
fi

if [[ -z "${DB_PASSWORD:-}" ]]; then
  echo "ERROR: DB_PASSWORD environment variable must be set." >&2
  exit 1
fi

echo "Restoring ${BACKUP_FILE} into ${DB_NAME} on ${DB_HOST}:${DB_PORT}..."
gunzip -c "${BACKUP_FILE}" | MYSQL_PWD="${DB_PASSWORD}" mysql \
  --host="${DB_HOST}" \
  --port="${DB_PORT}" \
  --user="${DB_USER}" \
  --default-character-set=utf8mb4 \
  "${DB_NAME}"
echo "Restore complete."
