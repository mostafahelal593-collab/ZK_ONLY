#!/usr/bin/env bash
# يُنشئ ملف .env للإنتاج من .env.production.example مع توليد الأسرار تلقائياً.
# الاستخدام:  ./scripts/generate_env.sh attendance.example.com [--force]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TEMPLATE="$ROOT/.env.production.example"
TARGET="$ROOT/.env"
DOMAIN="${1:-}"
FORCE="${2:-}"

if [[ -z "$DOMAIN" ]]; then
  echo "الاستخدام: $0 <النطاق أو IP السيرفر> [--force]" >&2
  exit 1
fi
if [[ -f "$TARGET" && "$FORCE" != "--force" ]]; then
  echo "الملف .env موجود بالفعل. استخدم --force للاستبدال (سيُحفظ نسخة احتياطية)." >&2
  exit 1
fi
[[ -f "$TARGET" ]] && cp "$TARGET" "$TARGET.bak.$(date +%Y%m%d%H%M%S)"

rand() { python3 -c "import secrets,sys; print(secrets.token_urlsafe(int(sys.argv[1])))" "$1"; }
SECRET_KEY="$(rand 50)"
DB_PASSWORD="$(rand 24)"

python3 - "$TEMPLATE" "$TARGET" "$DOMAIN" "$SECRET_KEY" "$DB_PASSWORD" <<'PY'
import sys
src, dst, domain, secret, dbpass = sys.argv[1:]
out = []
for line in open(src, encoding="utf-8"):
    if line.startswith("SECRET_KEY="):
        line = f"SECRET_KEY={secret}\n"
    elif line.startswith("DB_PASSWORD="):
        line = f"DB_PASSWORD={dbpass}\n"
    elif line.startswith("ALLOWED_HOSTS="):
        line = f"ALLOWED_HOSTS={domain},localhost,127.0.0.1\n"
    elif line.startswith(("CSRF_TRUSTED_ORIGINS=", "CORS_ALLOWED_ORIGINS=")):
        key = line.split("=", 1)[0]
        line = f"{key}=https://{domain},http://{domain}\n"
    out.append(line)
open(dst, "w", encoding="utf-8").writelines(out)
PY

chmod 600 "$TARGET"
echo "تم إنشاء $TARGET للنطاق: $DOMAIN"
echo "الخطوة التالية: عبّئ WHATSAPP_API_TOKEN و WHATSAPP_PHONE_NUMBER_ID ثم شغّل:"
echo "  docker compose up -d --build"
echo "  docker compose exec backend python manage.py verify_integrations"
