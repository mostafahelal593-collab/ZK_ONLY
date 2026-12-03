# مخطط علاقات الكيانات (ERD)

مبني على النماذج الفعلية في `backend/apps/*/models.py`. أسماء الجداول بصيغة `APP_MODEL` مبسّطة.

```mermaid
erDiagram
    USER ||--o{ AUDIT_LOG : creates
    BRANCH ||--o{ USER : "scopes"
    DEPARTMENT ||--o{ USER : "scopes"

    BRANCH ||--o{ DEPARTMENT : contains
    DEPARTMENT ||--o{ DEPARTMENT : "parent_dept"
    DEPARTMENT ||--o{ POSITION : has
    DEPARTMENT ||--o{ EMPLOYEE : employs
    BRANCH ||--o{ EMPLOYEE : employs
    POSITION ||--o{ EMPLOYEE : holds
    WORK_GROUP ||--o{ EMPLOYEE : groups
    EMPLOYEE ||--o{ EMPLOYEE : "manager"
    EMPLOYEE ||--o{ EMPLOYEE_TRANSFER : "transferred"
    EMPLOYEE ||--o{ EMPLOYEE_STATUS_HISTORY : "status changes"

    SHIFT ||--o{ SHIFT_ELIGIBILITY : used_in
    EMPLOYEE ||--o{ SHIFT_ELIGIBILITY : assigned
    WORK_GROUP ||--o{ WORK_SCHEDULE : follows
    WORK_SCHEDULE ||--o{ WORK_SCHEDULE_DAY : contains
    SHIFT ||--o{ WORK_SCHEDULE_DAY : "on day"
    EMPLOYEE ||--o{ SCHEDULE_EXCEPTION : has
    SHIFT ||--o{ SCHEDULE_EXCEPTION : "override shift"

    BRANCH ||--o{ DEVICE : hosts
    DEVICE ||--o{ RAW_PUNCH : receives
    DEVICE ||--o{ DEVICE_SYNC_LOG : logs
    DEVICE ||--o{ DEVICE_CONNECTION_LOG : logs
    EMPLOYEE ||--o{ RAW_PUNCH : punches

    EMPLOYEE ||--o{ ATTENDANCE_RECORD : has
    SHIFT ||--o{ ATTENDANCE_RECORD : matched
    RAW_PUNCH ||--o{ ATTENDANCE_RECORD : processed_to
    USER ||--o{ ATTENDANCE_RECORD : "reviewed_by"
    EMPLOYEE ||--o{ DAILY_SUMMARY : summarized
    ATTENDANCE_RECORD ||--o{ VIOLATION : generates
    VIOLATION ||--o| DEDUCTION : triggers
    EMPLOYEE ||--o{ DEDUCTION : "deducted"
    USER ||--o{ DEDUCTION : "approved_by (DEDUCTION_APPROVAL)"
    DEDUCTION_RULE ||--o{ DEDUCTION : governs
    DEDUCTION_RULE }o--o{ BRANCH : "applies to"
    EMPLOYEE ||--o{ LEAVE : requests

    USER ||--o{ REPORT_TEMPLATE : owns
    NOTIFICATION_TEMPLATE ||--o{ NOTIFICATION_HISTORY : used_by

    USER {
        int id PK
        string username
        string role "7 roles"
        int branch_id FK
        int department_id FK
    }
    AUDIT_LOG {
        int id PK
        int user_id FK
        string action
        string model_name
        bigint object_id
        json new_data
        ip ip_address
        datetime timestamp
    }
    BRANCH {
        int id PK
        string code UK
        string name_ar
    }
    DEPARTMENT {
        int id PK
        string code UK
        int branch_id FK
        int parent_dept_id FK
    }
    EMPLOYEE {
        int id PK
        string employee_id UK
        int device_user_id UK
        int branch_id FK
        int department_id FK
        string employment_status
        date joining_date
        bool is_deleted "soft delete"
    }
    SHIFT {
        int id PK
        string code UK
        time start_time
        time end_time
        bool is_overnight
        int grace_period_minutes
        decimal required_work_hours
    }
    DEVICE {
        int id PK "ZKDevice"
        string serial_number UK
        string protocol "tcp_ip|adms|push|mock"
        ip ip_address
        int port
    }
    RAW_PUNCH {
        int id PK "AttendanceRawLog (immutable)"
        int device_id FK
        int employee_id FK
        int device_user_id
        datetime timestamp
    }
    ATTENDANCE_RECORD {
        int id PK "AttendanceTransaction"
        int employee_id FK
        date date
        int shift_id FK
        string status
        decimal shift_match_confidence
        json shift_match_explanation
        bool requires_review
    }
    VIOLATION {
        int id PK
        int transaction_id FK
        string violation_type
        int violation_minutes
        bool requires_deduction
    }
    DEDUCTION {
        int id PK "DeductionRequest"
        int employee_id FK
        decimal deduction_amount
        string status
    }
    DEDUCTION_RULE {
        int id PK
        string rule_type "LATENESS|ABSENCE|EARLY_LEAVE"
        int threshold_minutes
        string deduction_type "FIXED|PERCENTAGE|PER_MINUTE"
        decimal deduction_value
        int grace_period_minutes
        bool requires_approval
    }
    REPORT_TEMPLATE {
        int id PK
        string report_key
        json filters
        int owner_id FK
    }
```

## ملاحظات
- **قيود التفرّد:** `AttendanceRawLog(device, device_user_id, timestamp)` تمنع تكرار البصمة، و`AttendanceTransaction(employee, date, shift)`.
- **الحذف الناعم:** كل النماذج الموروثة من `BaseModel` (الفروع، الأقسام، الموظفون، الورديات، الأجهزة) لا تُحذف فعلياً.
- **ثبات السجلات:** `AttendanceRawLog.delete()` و`AuditLog.save()` (للتعديل) يرفعان استثناءً.
- `DEDUCTION_APPROVAL` ممثلة بحقلي `approved_by / approved_at / status` داخل `DeductionRequest`.
