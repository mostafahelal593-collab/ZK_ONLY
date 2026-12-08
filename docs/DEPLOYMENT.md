# دليل النشر للإنتاج — نظام الحضور (TARABUT TECH)

> هذا الدليل يفترض سيرفراً جديداً يعمل بنظام Ubuntu 22.04 ونطاقاً (domain) يشير إلى عنوان IP الخاص بالسيرفر.

## 1. متطلبات السيرفر
| البند | الحد الأدنى | الموصى به |
|---|---|---|
| نظام التشغيل | Ubuntu 22.04 LTS | Ubuntu 22.04 LTS |
| الذاكرة | 4GB RAM | 8GB RAM |
| المعالج | 2 vCPU | 4 vCPU |
| التخزين | 40GB SSD | 80GB SSD |
| المنافذ | 80، 443 (و4370 عند استخدام Push) | — |

يجب أن يصل السيرفر إلى أجهزة البصمة عبر الشبكة (لبروتوكول TCP)، أو أن تصل الأجهزة إلى السيرفر (لبروتوكولي ADMS وPush).

## 2. تثبيت Docker وDocker Compose
```bash
sudo apt update && sudo apt install -y ca-certificates curl gnupg git
sudo install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/docker.gpg
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo $VERSION_CODENAME) stable" \
  | sudo tee /etc/apt/sources.list.d/docker.list > /dev/null
sudo apt update && sudo apt install -y docker-ce docker-ce-cli containerd.io docker-compose-plugin
sudo usermod -aG docker $USER   # ثم سجّل الخروج والدخول
docker compose version
```

## 3. تنزيل المشروع وإعداد ملف ‎.env
```bash
sudo mkdir -p /opt/attendance && sudo chown $USER /opt/attendance
git clone https://github.com/mostafahelal593-collab/ZK_ONLY.git /opt/attendance
cd /opt/attendance
# يُنشئ .env من .env.production.example ويولّد SECRET_KEY وDB_PASSWORD تلقائياً (صلاحيات 600)
./scripts/generate_env.sh attendance.example.com
nano .env   # عبّئ WHATSAPP_API_TOKEN و WHATSAPP_PHONE_NUMBER_ID (القسم 10)
```
القالب `.env.production.example` يشرح كل متغير بالعربية. أهمها:
| المتغير | الوصف |
|---|---|
| `SECRET_KEY` / `DB_PASSWORD` | تُولَّد تلقائياً بالسكريبت |
| `ALLOWED_HOSTS` / `CSRF_TRUSTED_ORIGINS` / `CORS_ALLOWED_ORIGINS` | تُضبط على النطاق تلقائياً |
| `SECURE_SSL_REDIRECT` / `SECURE_HSTS_SECONDS` | اتركها `False` / `0` حتى تركيب SSL (القسم 7) ثم `True` / `31536000` |
| `TIME_ZONE` | `Africa/Cairo` |
| `WHATSAPP_*` | راجع القسم 10 |
| `ZK_DEFAULT_PORT` / `ZK_DEFAULT_TIMEOUT` | افتراضيات أجهزة ZKTeco (الأجهزة نفسها تُضاف من الواجهة) |

بعد الإطلاق (القسم 4) افحص الجاهزية:
```bash
docker compose exec backend python manage.py verify_integrations
# اختبار إرسال فعلي لقالب hello_world إلى رقمك:
docker compose exec backend python manage.py verify_integrations --whatsapp-test-to 01xxxxxxxxx
```
الأمر يفحص: قوة SECRET_KEY، DEBUG، النطاق، HTTPS، PostgreSQL، Redis، صلاحية توكن WhatsApp (قراءة فقط)، والاتصال بكل جهاز ZKTeco مُضاف. ينتهي برمز خروج 1 إذا وُجد أي فشل.

## 4. الإطلاق
```bash
docker compose build
docker compose up -d
docker compose ps        # تأكد أن كل الخدمات Up
docker compose logs -f backend
```

## 5. تهيئة قاعدة البيانات
```bash
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py collectstatic --noinput
```

## 6. إنشاء المستخدم الأول (superuser)
```bash
docker compose exec backend python manage.py createsuperuser
```
ثم ادخل إلى `/admin/` وعيّن الدور `super_admin` للمستخدم، وأنشئ بقية المستخدمين بأدوارهم.

## 7. إعداد SSL/HTTPS باستخدام Certbot
```bash
sudo apt install -y certbot
docker compose stop nginx                       # تحرير المنفذ 80 مؤقتاً
sudo certbot certonly --standalone -d attendance.example.com -m admin@example.com --agree-tos -n
sudo cp /etc/letsencrypt/live/attendance.example.com/fullchain.pem ssl/
sudo cp /etc/letsencrypt/live/attendance.example.com/privkey.pem ssl/
docker compose start nginx
```
فعّل كتلة `listen 443 ssl` في `nginx/nginx.conf` ووجّه المنفذ 80 إلى HTTPS.
التجديد التلقائي (cron):
```cron
0 3 * * 1 certbot renew --pre-hook "docker compose -f /opt/attendance/docker-compose.yml stop nginx" --post-hook "cp /etc/letsencrypt/live/attendance.example.com/*.pem /opt/attendance/ssl/ && docker compose -f /opt/attendance/docker-compose.yml start nginx"
```

## 8. النسخ الاحتياطي التلقائي
السكريبت `docs/BACKUP.sh` يأخذ نسخة من قاعدة البيانات ويضغطها ويحذف النسخ الأقدم من 30 يوماً.
```bash
sudo mkdir -p /backups/attendance
chmod +x /opt/attendance/docs/BACKUP.sh
crontab -e
# أضف السطر:
0 2 * * * USE_DOCKER=1 /opt/attendance/docs/BACKUP.sh >> /var/log/attendance_backup.log 2>&1
```
الاستعادة:
```bash
gunzip -c /backups/attendance/backup_YYYYMMDD_HHMMSS.sql.gz | docker compose exec -T db psql "$DATABASE_URL"
```
يُنصح بنسخ مجلد `/backups` إلى تخزين خارجي (مثل S3 أو سيرفر آخر).

## 9. إضافة أجهزة ZKTeco
### أ) بروتوكول TCP/IP (السيرفر يسحب البيانات)
1. على الجهاز: ثبّت عنوان IP (Menu → Comm → Ethernet) والمنفذ 4370، وضع كلمة مرور الاتصال (Comm Key) إن وُجدت.
2. في النظام: الأجهزة ← إضافة جهاز: الاسم، الرقم التسلسلي، IP، المنفذ 4370، البروتوكول `TCP/IP`.
3. اضغط **اختبار الاتصال** ثم **مزامنة**. بعد ذلك تتم المزامنة تلقائياً كل 5 دقائق (Celery Beat).
4. اربط كل موظف برقمه على الجهاز (`device_user_id`).

### ب) بروتوكول ADMS (الجهاز يرسل البيانات)
1. أنشئ الجهاز في النظام بالبروتوكول `ADMS` وسجّل **الرقم التسلسلي الصحيح** و**المعرّف (ID)**.
2. على الجهاز (Menu → Comm → Cloud Server Setting / ADMS):
   - Server Address: نطاق السيرفر، Port: 443 (أو 80)
   - مسار الإرسال: `/api/devices/adms/push/<device_id>/?SN=<serial_number>`
3. السيرفر يتحقق من تطابق الرقم التسلسلي، ويحفظ البصمات، ويشغّل محرك الحضور تلقائياً.

> **ملاحظة:** بعض الأجهزة تستخدم بروتوكول iclock الافتراضي (`/iclock/cdata`)، وقد يحتاج ذلك إلى إعادة توجيه في nginx نحو المسار أعلاه. بروتوكول Push (المنفذ 4370) يحتاج إلى تشغيل listener منفصل على السيرفر الإنتاجي.

## 10. إعداد WhatsApp Business API
1. أنشئ تطبيقاً في [Meta for Developers](https://developers.facebook.com/) وأضف منتج WhatsApp.
2. احصل على: **Permanent Access Token** و**Phone Number ID**.
3. أنشئ قوالب الرسائل واعتمدها من Meta (تأخير، غياب، انقطاع جهاز).
4. أضف إلى `.env`:
```env
WHATSAPP_API_TOKEN=EAAG...
WHATSAPP_PHONE_NUMBER_ID=1234567890
WHATSAPP_API_VERSION=v19.0
WHATSAPP_DEFAULT_COUNTRY_CODE=20
```
5. أعد التشغيل: `docker compose up -d backend celery_worker celery_beat`.

## 11. التحديث إلى نسخة جديدة
```bash
cd /opt/attendance && git pull
docker compose build && docker compose up -d
docker compose exec backend python manage.py migrate
```

## 12. استكشاف الأخطاء
| المشكلة | الحل |
|---|---|
| خطأ 502 | `docker compose logs backend` |
| الأجهزة Offline | تأكد من وصول الشبكة: `docker compose exec backend nc -zv <ip> 4370` |
| المزامنة لا تعمل | `docker compose logs celery_beat celery_worker` |
| لا تصل رسائل واتساب | راجع صلاحية التوكن واعتماد القوالب، وجدول NotificationHistory في لوحة الإدارة |
