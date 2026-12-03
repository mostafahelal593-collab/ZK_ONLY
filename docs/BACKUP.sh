#!/bin/bash
# نسخ احتياطي يومي لقاعدة بيانات نظام الحضور (PostgreSQL)
# الاستخدام (cron يومياً 02:00):
#   0 2 * * * /opt/attendance/docs/BACKUP.sh >> /var/log/attendance_backup.log 2>&1
# المتغيرات: DATABASE_URL (مطلوب)، BACKUP_DIR، RETENTION_DAYS، USE_DOCKER=1 لاستخدام حاوية db
set -euo pipefail

DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="${BACKUP_DIR:-/backups/attendance}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
ENV_FILE="${ENV_FILE:-$(dirname "$0")/../.env}"

# تحميل .env إن وُجد
if [ -z "${DATABASE_URL:-}" ] && [ -f "$ENV_FILE" ]; then
  set -a; # shellcheck disable=SC1090
  . "$ENV_FILE"; set +a
fi
: "${DATABASE_URL:?DATABASE_URL غير معرّف}"

mkdir -p "$BACKUP_DIR"
FILE="$BACKUP_DIR/backup_$DATE.sql"
echo "[$(date)] بدء النسخ الاحتياطي → $FILE.gz"

if [ "${USE_DOCKER:-0}" = "1" ]; then
  docker compose exec -T db pg_dump "$DATABASE_URL" > "$FILE"
else
  pg_dump "$DATABASE_URL" > "$FILE"
fi
gzip "$FILE"

# حذف النسخ أقدم من 30 يوم
find "$BACKUP_DIR" -name "*.sql.gz" -mtime +"$RETENTION_DAYS" -delete
echo "[$(date)] تم بنجاح. الحجم: $(du -h "$FILE.gz" | cut -f1)"
