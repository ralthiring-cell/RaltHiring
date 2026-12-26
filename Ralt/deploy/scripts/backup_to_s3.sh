#!/usr/bin/env bash
# Scheduled MySQL 8 backup to S3-compatible bucket with checksum & retention pruning.
set -euo pipefail

DB_HOST="${DB_HOST:-127.0.0.1}"
DB_PORT="${DB_PORT:-3306}"
DB_NAME="${DB_NAME:?Set DB_NAME}"
DB_USER="${DB_USER:?Set DB_USER}"
DB_PASSWORD="${DB_PASSWORD:?Set DB_PASSWORD}"
BACKUP_DIR="${BACKUP_DIR:-/tmp/ralt_backups}"
BACKUP_S3_BUCKET="${BACKUP_S3_BUCKET:-}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"

mkdir -p "${BACKUP_DIR}"
TS="$(date -u +%Y%m%d_%H%M%S)"
ARCHIVE="${BACKUP_DIR}/${DB_NAME}_${TS}.sql.gz"

echo "[backup] Dumping ${DB_NAME} -> ${ARCHIVE}"
MYSQL_PWD="${DB_PASSWORD}" mysqldump \
  --host="${DB_HOST}" \
  --port="${DB_PORT}" \
  --user="${DB_USER}" \
  --single-transaction \
  --routines \
  --triggers \
  --set-gtid-purged=OFF \
  "${DB_NAME}" | gzip -9 > "${ARCHIVE}"

sha256sum "${ARCHIVE}" > "${ARCHIVE}.sha256"
echo "[backup] Checksum written: ${ARCHIVE}.sha256"

if [[ -n "${BACKUP_S3_BUCKET}" ]]; then
  AWS_ARGS=()
  [[ -n "${AWS_S3_ENDPOINT_URL:-}" ]] && AWS_ARGS+=(--endpoint-url "${AWS_S3_ENDPOINT_URL}")
  aws s3 cp "${ARCHIVE}" "s3://${BACKUP_S3_BUCKET}/mysql/${DB_NAME}_${TS}.sql.gz" "${AWS_ARGS[@]}"
  aws s3 cp "${ARCHIVE}.sha256" "s3://${BACKUP_S3_BUCKET}/mysql/${DB_NAME}_${TS}.sql.gz.sha256" "${AWS_ARGS[@]}"
  echo "[backup] Uploaded to s3://${BACKUP_S3_BUCKET}/mysql/"
fi

# Local retention cleanup
find "${BACKUP_DIR}" -name "${DB_NAME}_*.sql.gz*" -mtime +"${BACKUP_RETENTION_DAYS}" -delete
echo "[backup] Complete (retention: ${BACKUP_RETENTION_DAYS} days)."
