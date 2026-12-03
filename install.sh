#!/usr/bin/env bash
# ==============================================================================
# مثبّت نظام الحضور الذكي — TARABUT TECH (Ubuntu / Debian Linux)
# الاستخدام:
#   chmod +x install.sh
#   ./install.sh                     # تفاعلي
#   ./install.sh attendance.misrscan.com
# ==============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "============================================================"
echo "  مثبّت نظام الحضور الذكي وإدارة القوى العاملة — TARABUT TECH"
echo "============================================================"
echo

# 1) التأكد من وجود Docker وDocker Compose
if ! command -v docker >/dev/null 2>&1; then
  echo "[1/6] Docker غير مثبّت. جاري تثبيت Docker..."
  if [[ "$EUID" -ne 0 ]] && ! command -v sudo >/dev/null 2>&1; then
    echo "خطأ: يرجى تشغيل السكريبت بصلاحيات sudo أو تثبيت Docker أولاً." >&2
    exit 1
  fi
  SUDO=""
  [[ "$EUID" -ne 0 ]] && SUDO="sudo"
  $SUDO apt-get update -y
  $SUDO apt-get install -y ca-certificates curl gnupg
  $SUDO install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg | $SUDO gpg --dearmor -o /etc/apt/keyrings/docker.gpg
  $SUDO chmod a+r /etc/apt/keyrings/docker.gpg
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "$VERSION_CODENAME") stable" \
    | $SUDO tee /etc/apt/sources.list.d/docker.list >/dev/null
  $SUDO apt-get update -y
  $SUDO apt-get install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
  echo "تم تثبيت Docker بنجاح."
else
  echo "[1/6] Docker مثبّت بالفعل: $(docker --version)"
fi

if ! docker compose version >/dev/null 2>&1; then
  echo "خطأ: إضافة docker compose (v2) غير موجودة." >&2
  exit 1
fi

# 2) تحديد النطاق أو عنوان IP السيرفر
DOMAIN="${1:-}"
if [[ -z "$DOMAIN" ]]; then
  DEFAULT_IP="$(hostname -I 2>/dev/null | awk '{print $1}' || echo 'localhost')"
  read -r -p "أدخل النطاق أو IP السيرفر [الافتراضي: ${DEFAULT_IP}]: " DOMAIN
  DOMAIN="${DOMAIN:-$DEFAULT_IP}"
fi

# 3) توليد ملف .env والأسرار تلقائياً
echo "[2/6] إعداد ملف البيئة .env للنطاق/العنوان: $DOMAIN"
if [[ -f "$ROOT/.env" ]]; then
  echo "  -> ملف .env موجود بالفعل (سيتم الاحتفاظ به دون استبدال)."
else
  bash "$ROOT/scripts/generate_env.sh" "$DOMAIN"
fi

# 4) بناء وتشغيل الحاويات
echo "[3/6] بناء وتشغيل خدمات النظام عبر Docker Compose..."
docker compose up -d --build

echo "  -> انتظار جاهزية قاعدة البيانات والواجهة الخلفية..."
for i in $(seq 1 30); do
  if docker compose exec -T backend python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/')" >/dev/null 2>&1; then
    break
  fi
  sleep 2
done

# 5) تهيئة قاعدة البيانات والملفات الثابتة
echo "[4/6] تشغيل الترحيلات (migrate) وتجميع الملفات الثابتة (collectstatic)..."
docker compose exec -T backend python manage.py migrate --noinput
docker compose exec -T backend python manage.py collectstatic --noinput

# 6) إنشاء أول مدير نظام (إذا لم يوجد مستخدمون بعد)
echo "[5/6] التحقق من وجود حساب مدير النظام (superuser)..."
HAS_SUPERUSER="$(docker compose exec -T backend python manage.py shell -c "from django.contrib.auth import get_user_model; print(get_user_model().objects.filter(is_superuser=True).exists())" 2>/dev/null | tr -d '\r\n' || echo 'False')"
if [[ "$HAS_SUPERUSER" != "True" ]]; then
  echo "  -> لم يتم العثور على مدير نظام. أنشئ حساب المدير الآن:"
  docker compose exec backend python manage.py createsuperuser || true
else
  echo "  -> يوجد مدير نظام مسجّل بالفعل."
fi

# 7) فحص الجاهزية والتكاملات
echo "[6/6] فحص الجاهزية والتكاملات (verify_integrations)..."
docker compose exec -T backend python manage.py verify_integrations || true

echo
echo "============================================================"
echo "  اكتمل التثبيت!"
echo "  - الواجهة:         http://${DOMAIN}/"
echo "  - لوحة الإدارة:     http://${DOMAIN}/admin/"
echo "  - توثيق الـ API:    http://${DOMAIN}/api/docs/"
echo "  - ملاحظة: لإضافة بيانات WhatsApp عدّل ملف .env ثم نفّذ:"
echo "            docker compose up -d"
echo "============================================================"
