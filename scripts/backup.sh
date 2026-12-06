#!/bin/sh
# PostgreSQL dump — qo'lda ishlatish uchun (CLAUDE.md 16).
# gzip + rotatsiya. Avval vaqtincha faylga yozadi, shuning uchun xatoda buzilgan dump qolmaydi.
set -eu

BACKUP_DIR="${BACKUP_DIR:-/backups}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT="${BACKUP_DIR}/db_${STAMP}.sql.gz"
TMP="${OUT}.tmp"

mkdir -p "$BACKUP_DIR"
trap 'rm -f "$TMP"' EXIT

echo "[$(date -Iseconds)] backup boshlandi → ${OUT}"
pg_dump --clean --if-exists --no-owner --no-privileges | gzip > "$TMP"

gzip -t "$TMP"
SIZE="$(wc -c < "$TMP")"
if [ "$SIZE" -lt 1000 ]; then
  echo "XATO: backup fayli juda kichik (${SIZE} bayt)" >&2
  exit 1
fi

mv "$TMP" "$OUT"
find "$BACKUP_DIR" -name 'db_*.sql.gz' -mtime "+${RETENTION_DAYS}" -delete

echo "[$(date -Iseconds)] backup tayyor (${SIZE} bayt)"
