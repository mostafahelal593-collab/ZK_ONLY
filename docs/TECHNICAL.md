# التوثيق التقني — نظام الحضور (TARABUT TECH)

## 1. معمارية النظام
```
 [أجهزة ZKTeco] --TCP 4370--> (Celery worker: sync)          (React SPA)
       |  \--HTTP ADMS push--> /api/devices/adms/push/        |
       v                                                       v
  ┌──────────── Nginx (reverse proxy, SSL) ─────────────────────────┐
  │   /api, /admin  →  Django + DRF (gunicorn)   |  /  → frontend    │
  └──────────────────────────────────────────────────────────────────┘
        |                      |                       |
   PostgreSQL 16           Redis (broker/cache)    Celery worker + beat
```
| الطبقة | التقنية |
|---|---|
| Backend | Django + Django REST Framework + SimpleJWT (مع blacklist) + drf-spectacular |
| Frontend | React 18 + TypeScript + Vite + Tailwind + Redux Toolkit/RTK Query، عربي RTL افتراضياً |
| المهام الخلفية | Celery + Redis (المزامنة الدورية، معالجة الحضور، التقارير اليومية) |
| التقارير | openpyxl (Excel) + reportlab مع arabic-reshaper/python-bidi (PDF عربي) |
| النشر | Docker Compose + Nginx |

### التطبيقات (backend/apps)
| التطبيق | المسؤولية |
|---|---|
| `core` | نماذج أساسية (طوابع زمنية، حذف ناعم، created_by/updated_by)، middleware للـ IP وسجل المراجعة |
| `accounts` | المستخدم المخصص (7 أدوار)، JWT، AuditLog، الصلاحيات |
| `employees` | الفروع والأقسام والوظائف والموظفون، النقل، تاريخ الحالة، فترة الاختبار |
| `shifts` | الورديات، الأهلية، جداول العمل، الاستثناءات |
| `attendance` | البصمات الخام، المعاملات، المخالفات، الخصومات، **DeductionRule**، المحرك (`engine.py`)، حساب الخصم (`deductions.py`) |
| `devices` | أجهزة ZKTeco، المحولات، خدمة المزامنة، استقبال ADMS |
| `reports` | 13 مولّد تقرير (`generators.py`) + ReportTemplate |
| `notifications` | WhatsApp Cloud API والقوالب والسجل |

## 2. محرك الحضور الذكي (`apps/attendance/engine.py`)
لكل يوم عمل وموظف، يأخذ `AttendanceProcessor` البصمات الخام (أول بصمة = دخول، وآخر بصمة = خروج، وأي بصمتين خلال دقيقتين تُعاملان كبصمة واحدة). ثم يقيّم `ShiftMatcher` كل وردية مؤهلة بالأوزان التالية:

| العامل | الوزن | طريقة الحساب |
|---|---|---|
| القرب من بداية الوردية (Proximity) | **40** | مبكر حتى 30 دقيقة: 90–95 · داخل السماح: 80–90 · متأخر حتى ساعة بعد السماح: 40–70 · بعدها يتناقص · أبكر من 30 دقيقة: يتناقص من 60 |
| مكافأة فترة السماح (Grace) | **20** | 100 إذا كانت البصمة داخل السماح أو مبكرة، وإلا 0 |
| السجل التاريخي (History) | **15** | نسبة آخر 10 أيام كانت على هذه الوردية (50 إن لم يوجد سجل) |
| مدة العمل (Duration) | **15** | نسبة الساعات الفعلية إلى المطلوبة: 0.9–1.2 → 100، و0.75–0.9 → 75، ... (50 بدون انصراف) |
| مطابقة اليوم (Day match) | **10** | 100 إذا كان اليوم ضمن `applicable_days`، وإلا 10 |

`الدرجة = Σ(درجة العامل × الوزن) / 100`

### حدود الثقة
| الدرجة | القرار | الإجراء |
|---|---|---|
| **≥ 80%** | `confirmed` | تأكيد تلقائي |
| **60% – 80%** | `probable` | تُحفظ وتُرسل لقائمة المراجعة |
| **< 60%** | `ambiguous` | مراجعة إلزامية، و**لا خصم تلقائي** (`requires_deduction=False`، و`calculate_deduction` يعيد 0) |

حالات إضافية تُرسل إلى المراجعة: فرق أقل من 5 نقاط بين أفضل ورديتين، أو انصراف مفقود، أو عدم وجود وردية مؤهلة.
كل القرارات تُحفظ في `shift_match_explanation`: المرشحون، ودرجة كل عامل، وسجل القرار النصي.
**الوردية الليلية:** نافذة البصمات تمتد من 12 ظهراً حتى 12 ظهر اليوم التالي.
**المراجعة اليدوية:** البند المعتمد يدوياً (`is_manually_reviewed`) لا يعيد المحرك احتسابه.

### قواعد الخصم (`DeductionRule` + `deductions.py`)
- `rule_type`: LATENESS / ABSENCE / EARLY_LEAVE
- `deduction_type`: FIXED (مبلغ ثابت) / PER_MINUTE (لكل دقيقة بعد السماح) / PERCENTAGE (نسبة من الأجر اليومي)
- تُطبَّق القاعدة الخاصة بفرع الموظف أولاً، ثم القاعدة العامة (التي لا ترتبط بأي فرع).
- `threshold_minutes` و`grace_period_minutes` يحددان متى تبدأ القاعدة.
- `requires_approval` يعني أن الخصم يمر عبر `DeductionRequest` ويحتاج اعتماد معتمد الخصومات.

## 3. خدمة ZKTeco — المحولات
كل المحولات ترث من `BaseZKAdapter` (`connect / disconnect / get_attendance_logs / get_device_info / test_connection`)، ويُختار المحول من `registry.py` حسب `ZKDevice.protocol`.

| المحول | الملف | الاتجاه | الحالة |
|---|---|---|---|
| **TCP/IP** | `tcp_adapter.py` (pyzk) | السيرفر يسحب من الجهاز على 4370 | جاهز، ولم يُختبر على جهاز حقيقي |
| **ADMS** | `adms_adapter.py` + `ADMSPushView` | الجهاز يرسل HTTP POST إلى `/api/devices/adms/push/{device_id}/` | جاهز. التحقق بالرقم التسلسلي (`SN` في query أو `serial_number` في الجسم أو ترويسة `X-Device-Serial`). يقبل JSON أو نص ATTLOG |
| **Push** | `push_adapter.py` | الجهاز يرسل عبر TCP إلى منفذ 4370 على السيرفر | هيكل وواجهة + buffer. **يحتاج تفعيل listener على السيرفر الإنتاجي** |
| **Mock** | `mock_adapter.py` | بيانات وهمية | للتطوير والاختبار فقط |

**منع التكرار:** قيد التفرّد `(device, device_user_id, timestamp)`، وفحص في `DeviceSyncService._save_logs`.
بعد استقبال بيانات ADMS تُشغَّل المهمة `process_employee_days` للأيام المتأثرة بشكل غير متزامن.

## 4. مهام Celery وجدولتها
| المهمة | الجدولة | الوصف |
|---|---|---|
| `apps.devices.tasks.sync_all_devices` | كل 5 دقائق | يجدول `sync_device` لكل جهاز نشط (مع 3 محاولات إعادة) |
| `apps.devices.tasks.process_daily_attendance` | يومياً 01:30 | تشغيل المحرك لكل الموظفين لليوم المحدد |
| `apps.notifications.tasks.send_daily_absence_report` | يومياً 08:00 | تقرير الغياب عبر واتساب |
| `apps.devices.tasks.process_employee_days` | عند الطلب | بعد ADMS push |
| `apps.notifications.tasks.notify_device_offline` | عند الطلب | عند انقطاع جهاز |

## 5. نظام الصلاحيات السبعة
مُعرَّف في `accounts/models.py: CustomUser.Role` و`accounts/permissions.py`:
`super_admin`، `hr_manager`، `hr_employee`، `branch_manager`، `dept_manager`، `it_admin`، `deduction_approver`.
- مدير النظام (أو `is_superuser`) يتجاوز كل الفحوص.
- `IsHREmployee` يسمح لـ hr_manager وhr_employee، و`IsDeductionApprover` يسمح لـ deduction_approver وhr_manager.
- التقارير تُقيَّد تلقائياً بفرع مدير الفرع أو قسم مدير القسم.
- `AuditLogMiddleware` يسجّل كل POST/PUT/PATCH/DELETE ناجح، مع إخفاء الحقول الحساسة.

## 6. واجهات API الكاملة
التوثيق التفاعلي: `/api/docs/` (Swagger)، والمخطط: `/api/schema/`. كل المسارات تتطلب `Authorization: Bearer <access>` باستثناء تسجيل الدخول والتجديد وADMS push.

### المصادقة والمستخدمون
| Method | المسار | الوصف |
|---|---|---|
| POST | `/api/auth/login/` | تسجيل الدخول ← access + refresh |
| POST | `/api/auth/refresh/` | تجديد التوكن (مع تدوير وإبطال القديم) |
| POST | `/api/auth/logout/` | إبطال refresh token |
| GET/PATCH | `/api/auth/me/` | المستخدم الحالي |
| CRUD | `/api/users/` | المستخدمون (مدير النظام) |
| GET | `/api/audit-logs/` | سجل المراجعة |

### الهيكل التنظيمي والموظفون
| Method | المسار |
|---|---|
| CRUD | `/api/branches/`، `/api/branches/{id}/employees/` |
| CRUD | `/api/departments/`، `/api/positions/`، `/api/work-groups/` |
| CRUD | `/api/employees/` |
| POST | `/api/employees/{id}/transfer/`، `/activate/`، `/deactivate/` |
| GET | `/api/employees/{id}/history/`، `/attendance_summary/` |

### الورديات والإجازات
| Method | المسار |
|---|---|
| CRUD | `/api/shifts/`، `/api/shift-eligibilities/`، `/api/work-schedules/`، `/api/schedule-exceptions/`، `/api/holidays/` |
| CRUD + POST | `/api/leaves/`، `/api/leaves/{id}/approve/`، `/api/leaves/{id}/reject/` |

### الحضور
| Method | المسار |
|---|---|
| GET | `/api/attendance/raw-logs/` |
| GET | `/api/attendance/transactions/`، `/review_queue/`، `/{id}/explanation/` |
| POST | `/api/attendance/transactions/process/`، `/{id}/review/` |
| GET/POST | `/api/attendance/violations/`، `/{id}/excuse/` |
| GET/POST | `/api/attendance/deductions/`، `/{id}/approve/`، `/{id}/reject/` |
| GET | `/api/attendance/daily-summaries/` |

### الأجهزة
| Method | المسار |
|---|---|
| CRUD | `/api/devices/` |
| POST | `/api/devices/{id}/sync/`، `/api/devices/{id}/test_connection/`، `/api/devices/sync_all/` |
| GET | `/api/devices/{id}/sync_logs/`، `/api/devices/sync-logs/`، `/api/devices/connection-logs/` |
| POST | `/api/devices/adms/push/{device_id}/?SN=...` (بدون JWT) |

### التقارير
| Method | المسار | الوصف |
|---|---|---|
| GET | `/api/reports/` | قائمة التقارير الـ 13 مع فلاترها |
| GET | `/api/reports/{key}/?date_from=&date_to=&branch=&department=&employee=&month=&date=` | بيانات JSON |
| GET | `/api/reports/{key}/export/?format=excel\|pdf` | تنزيل الملف |
| CRUD | `/api/reports/templates/` | قوالب التقارير المحفوظة |

مفاتيح التقارير: `daily_attendance`، `monthly_summary`، `absence`، `lateness`، `overtime`، `deductions`، `by_department`، `by_branch`، `leaves`، `shift_compliance`، `device_sync`، `manual_review`، `employee_detail`.

## 7. الاختبارات
```bash
cd backend
pip install -r requirements/development.txt
pytest
```
تغطي الاختبارات: المحرك (المطابقة، الثقة، المراجعة، التفسير، الخصم)، الموظفين (النقل، الإيقاف، فترة الاختبار)، المصادقة (JWT، التجديد، الخروج)، المحولات (Mock وADMS وPush ومنع التكرار وADMS push view)، سجل المراجعة، والتقارير الـ 13 (JSON وExcel وPDF).
