# نظام الحضور الذكي وإدارة القوى العاملة

نظام متكامل لإدارة حضور موظفي المركز الطبي: ربط أجهزة بصمة ZKTeco، ومحرك ذكي يطابق البصمات مع الورديات ويعطي كل قرار درجة ثقة، ومراجعة يدوية للحالات غير المؤكدة، وتنبيهات عبر WhatsApp، ولوحة تحكم عربية تُعرض من اليمين لليسار (RTL).

## المكونات

| المكون | التقنية |
|---|---|
| الواجهة الخلفية (Backend) | Django 5 + DRF + JWT |
| قاعدة البيانات | PostgreSQL 16 |
| المهام الخلفية | Celery + Redis (Worker + Beat) |
| الواجهة الأمامية | React 18 + TypeScript + Vite + Tailwind + Redux Toolkit/RTK Query |
| الخادم الوسيط | Nginx (وكيل عكسي reverse proxy أمام الـ API، ويقدّم صفحات الواجهة SPA) |
| الإشعارات | WhatsApp Business Cloud API الرسمية من Meta |

## متطلبات التشغيل

- Docker 24 أو أحدث، وDocker Compose v2
- ذاكرة 4 جيجابايت على الأقل
- اتصال شبكي بين الخادم وأجهزة البصمة (منفذ TCP رقم 4370 افتراضياً)
- (اختياري) حساب WhatsApp Business على Meta مع قوالب رسائل معتمدة

## خطوات الإعداد

```bash
# 1) انسخ ملف البيئة وعدّل القيم (وأهمها SECRET_KEY وكلمة مرور قاعدة البيانات)
cp .env.example .env

# 2) ابنِ الحاويات وشغّلها
docker compose up -d --build

# 3) تابع السجلات
docker compose logs -f backend
```

بعد التشغيل:
- الواجهة: `http://localhost/`
- توثيق الـ API (Swagger): `http://localhost/api/docs/`
- لوحة إدارة Django: `http://localhost/admin/`

> عند تشغيل الواجهة وراء HTTPS، ضع الشهادات في مجلد `ssl/` وفعّل كتلة 443 في `nginx/nginx.conf`، ثم اضبط `SECURE_SSL_REDIRECT=True`.

## إنشاء أول مستخدم

```bash
docker compose exec backend python manage.py createsuperuser
```

بعد إنشائه سجّل الدخول من الواجهة. يمكنك من لوحة `/admin/` ضبط دور المستخدم (`super_admin`، `hr_manager`، `it_admin`...) وإضافة رقم هاتفه ليصله تقرير الغياب اليومي وتنبيهات الأجهزة على WhatsApp.

## إضافة جهاز ZKTeco

1. وصّل الجهاز بالشبكة نفسها، واضبط له عنوان IP ثابتاً من قائمة الجهاز (Comm → Ethernet).
2. تأكد أن الخادم يصل إلى الجهاز: `nc -vz 192.168.1.201 4370`
3. أضف الجهاز بإحدى طريقتين:
   - من `/admin/` ← الأجهزة ← إضافة، أو
   - عبر الـ API:
   ```bash
   curl -X POST http://localhost/api/devices/ \
     -H "Authorization: Bearer <ACCESS_TOKEN>" -H "Content-Type: application/json" \
     -d '{"name":"جهاز الاستقبال","serial_number":"ABC123","ip_address":"192.168.1.201","port":4370,"protocol":"tcp_ip","branch":1}'
   ```
4. افتح صفحة **الأجهزة** في الواجهة واضغط «اختبار الاتصال» ثم «مزامنة».
5. اربط كل موظف بجهاز البصمة بكتابة رقمه على الجهاز في حقل «رقم المستخدم على جهاز البصمة» (`device_user_id`) من نموذج الموظف.

> للتجربة دون جهاز حقيقي اختر البروتوكول `mock`. هذا محوّل محاكاة يولّد بصمات تجريبية، وتظهر بجانب الجهاز في الواجهة شارة «محاكاة».

## المهام المجدولة (Celery Beat)

| المهمة | التوقيت |
|---|---|
| مزامنة جميع الأجهزة | كل 5 دقائق |
| معالجة حضور اليوم السابق (محرك المطابقة) | يومياً 01:30 |
| تقرير الغياب اليومي عبر WhatsApp | يومياً 08:00 |
| تنبيه انفصال جهاز | فوراً، عند فشل مزامنة جهاز كان متصلاً |

## إعداد WhatsApp

1. أنشئ تطبيقاً في Meta for Developers وفعّل فيه منتج WhatsApp.
2. ضع `WHATSAPP_API_TOKEN` و`WHATSAPP_PHONE_NUMBER_ID` في ملف `.env`.
3. اعتمد قوالب الرسائل التالية باللغة العربية (`ar`):
   - `attendance_late_alert` و`attendance_absent_alert` و`attendance_missing_checkout`: ثلاثة متغيرات (الاسم، التاريخ، الدقائق)
   - `daily_absence_report`: أربعة متغيرات (التاريخ، عدد الغائبين، عدد المتأخرين، عدد حالات الخروج المفقود)
   - `device_offline_alert`: ثلاثة متغيرات (الجهاز، الفرع، الوقت)

إذا لم تُضبط بيانات WhatsApp يتخطى النظام الإرسال ويسجل تحذيراً، ولا تتوقف أي مهمة بسبب ذلك. تُحفظ كل رسالة ونتيجة إرسالها في `NotificationHistory`.

## التطوير المحلي

```bash
# الواجهة الخلفية
cd backend && pip install -r requirements/development.txt
DJANGO_SETTINGS_MODULE=config.settings.development python manage.py migrate
DJANGO_SETTINGS_MODULE=config.settings.development python manage.py runserver 8000

# الواجهة الأمامية (تحوّل طلبات /api تلقائياً إلى المنفذ 8000)
cd frontend && npm install && npm run dev   # http://localhost:3000
```

## هيكل المشروع

```
attendance_system/
├── backend/          # Django: accounts, employees, shifts, attendance (المحرك), devices (ZKTeco), notifications, reports
├── frontend/         # React RTL: لوحة التحكم، الموظفون، الحضور، المراجعة، الورديات، الأجهزة، التقارير
├── nginx/nginx.conf  # الوكيل العكسي
├── docker-compose.yml
└── .env.example
```
