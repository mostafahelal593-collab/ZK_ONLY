<div dir="rtl">

<p align="center">
  <img src="frontend/public/logo.png" alt="TARABUT TECH" width="220" />
</p>

# نظام الحضور الذكي وإدارة القوى العاملة — TARABUT TECH

نظام متكامل لإدارة حضور الموظفين في المراكز الطبية متعددة الفروع: ربط أجهزة بصمة **ZKTeco**، ومحرك حضور ذكي يطابق البصمات مع الورديات بدرجات ثقة، وقائمة مراجعة يدوية للحالات غير المؤكدة، و**13 تقريراً** بتصدير Excel وPDF، وتنبيهات عبر **WhatsApp Business Cloud API**، وواجهة عربية كاملة (RTL) بسبعة أدوار صلاحيات.

---

## التثبيت السريع على السيرفر (Docker)

### المتطلبات
- **Ubuntu 22.04 LTS** (أو أي خادم Linux يدعم Docker 24+ وDocker Compose v2)
- **4GB RAM** و**2 vCPU** و**40GB SSD** كحد أدنى
- اتصال شبكي مع أجهزة ZKTeco (منفذ `4370` افتراضياً)

### خطوات التشغيل

```bash
# 1) استنساخ المستودع
sudo mkdir -p /opt/attendance && sudo chown $USER /opt/attendance
git clone https://github.com/mostafahelal593-collab/ZK_ONLY.git /opt/attendance
cd /opt/attendance

# 2) توليد ملف .env والأسرار تلقائياً (SECRET_KEY وDB_PASSWORD بصلاحيات 600)
./scripts/generate_env.sh attendance.example.com
nano .env   # أضف WHATSAPP_API_TOKEN و WHATSAPP_PHONE_NUMBER_ID (اختياري)

# 3) بناء وتشغيل جميع الخدمات
docker compose up -d --build

# 4) تهيئة قاعدة البيانات وإنشاء أول مدير نظام
docker compose exec backend python manage.py migrate
docker compose exec backend python manage.py collectstatic --noinput
docker compose exec backend python manage.py createsuperuser

# 5) فحص جاهزية البيئة وقاعدة البيانات وRedis وWhatsApp وأجهزة ZKTeco
docker compose exec backend python manage.py verify_integrations
```

> **ملاحظة مهمة حول HTTPS:** اترك `SECURE_SSL_REDIRECT=False` و`SECURE_HSTS_SECONDS=0` في `.env` حتى تركيب شهادة SSL عبر Certbot، ثم فعّلهما كما هو مشروح في [دليل النشر الكامل](docs/DEPLOYMENT.md).

### روابط النظام بعد التشغيل
| الرابط | الوصف |
|---|---|
| `http://<السيرفر>/` | واجهة النظام (React RTL) |
| `http://<السيرفر>/api/docs/` | توثيق الـ API التفاعلي (Swagger) |
| `http://<السيرفر>/admin/` | لوحة إدارة Django (لضبط دور `super_admin` وإدارة المستخدمين) |
| `http://<السيرفر>/api/health/` | نقطة فحص صحة النظام وقاعدة البيانات |

---

## أبرز المميزات

- **محرك الحضور الذكي (`apps/attendance/engine.py`):** يطابق البصمات مع الورديات المؤهلة بأوزان `(40/20/15/15/10)` مع درجة ثقة لكل قرار:
  - ثقة **≥ 80%**: اعتماد تلقائي.
  - ثقة **< 80%** أو تقارب بين ورديتين أو خروج مفقود: يُحوَّل إلى **قائمة المراجعة اليدوية**.
  - ثقة **< 60%**: لا يُطبَّق أي خصم تلقائي.
  - السجلات الخام للبصمات (`AttendanceRawLog`) **لا تُحذف أبداً**.
- **تكامل أجهزة ZKTeco:** معمارية محوّلات تدعم `tcp_ip` و`adms` و`push`، بالإضافة إلى محوّل `mock` للتجربة بدون جهاز حقيقي.
- **استيراد قاعدة بيانات بصمة ZK (`apps/zk_import`):** رفع ملف `att2000.mdb` (أو مضغوط ZIP/RAR حتى 1GB) من برنامج ZKTime/Att2000 القديم مع معاينة الأعداد قبل البدء، ثم استيراد الأقسام (بالتسلسل الهرمي) والموظفين والقوالب والأجهزة وسجلات الحضور الخام في الخلفية عبر Celery مع شريط تقدم. الاستيراد **آمن للتكرار** (تم التحقق على ملف حقيقي: 945 موظفاً و390,493 سجلاً، والتشغيل الثاني أنشأ 0). متاح أيضاً عبر الأمر `python manage.py import_zk_mdb`. كما يمكن إضافة جهاز بعنوان IP فقط وسحب سجلاته ومستخدميه فوراً.
- **التقارير والتصدير:** 13 تقريراً (الحضور اليومي، الملخص الشهري، الغياب، التأخيرات، الإضافي، الخصومات، مقارنة الفروع والأقسام، الإجازات، الالتزام بالورديات، مزامنة الأجهزة، المراجعات اليدوية) مع تصدير **Excel** و**PDF**.
- **إشعارات WhatsApp الرسمية:** تنبيهات التأخير والغياب والخروج المفقود، وتقرير الغياب اليومي، وتنبيه انقطاع الأجهزة عبر Meta Cloud API.
- **الصلاحيات والتدقيق:** 7 أدوار (`super_admin`، `hr_manager`، `hr_employee`، `branch_manager`، `department_manager`، `it_admin`، `viewer`) مع سجل مراجعة شامل (`AuditLog`).

---

## المكونات التقنية

| المكون | التقنية |
|---|---|
| الواجهة الخلفية | Django 5 + Django REST Framework + SimpleJWT |
| قاعدة البيانات | PostgreSQL 16 |
| المهام الخلفية والجدولة | Celery Worker + Celery Beat + Redis 7 |
| الواجهة الأمامية | React 18 + TypeScript + Vite + Tailwind CSS + RTK Query |
| الخادم الوسيط | Nginx (Reverse Proxy + تقديم الواجهة SPA) |
| الحاويات | Docker Compose |

---

## المهام المجدولة (Celery Beat)

| المهمة | التوقيت |
|---|---|
| مزامنة جميع أجهزة ZKTeco النشطة | كل 5 دقائق |
| معالجة حضور اليوم السابق (محرك المطابقة) | يومياً 01:30 |
| إرسال تقرير الغياب اليومي عبر WhatsApp | يومياً 08:00 |
| تنبيه انقطاع جهاز البصمة | فورياً عند فشل المزامنة |

---

## الوثائق والملفات المرجعية

| الملف | المحتوى |
|---|---|
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | دليل النشر للإنتاج كاملاً (Docker، SSL/Certbot، WhatsApp، استكشاف الأعطال) |
| [docs/USER_GUIDE.md](docs/USER_GUIDE.md) | دليل المستخدم (الموظفون، الورديات، قائمة المراجعة، التقارير) |
| [docs/TECHNICAL.md](docs/TECHNICAL.md) | التوثيق الفني والمعمارية ونقاط النهاية |
| [docs/ERD.md](docs/ERD.md) | مخطط جداول قاعدة البيانات والعلاقات |
| [docs/BACKUP.sh](docs/BACKUP.sh) | سكريبت النسخ الاحتياطي التلقائي لقاعدة البيانات |
| [.env.production.example](.env.production.example) | قالب متغيرات الإنتاج مشروحاً بالعربية |
| [scripts/generate_env.sh](scripts/generate_env.sh) | سكريبت توليد ملف `.env` والأسرار تلقائياً |

---

## التطوير المحلي والاختبارات

```bash
# الواجهة الخلفية
cd backend
pip install -r requirements/development.txt
DJANGO_SETTINGS_MODULE=config.settings.development python manage.py migrate
DJANGO_SETTINGS_MODULE=config.settings.development python manage.py runserver 8000

# تشغيل الاختبارات (61 اختباراً)
pytest

# الواجهة الأمامية
cd frontend
npm install
npm run dev   # http://localhost:3000
```

</div>
