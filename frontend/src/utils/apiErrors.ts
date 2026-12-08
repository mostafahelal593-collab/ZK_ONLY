/**
 * استخراج رسائل أخطاء الـ API وعرضها بالعربي.
 * يدعم صيغة الخادم الموحدة {success, message, errors:{field:[...]}} والصيغة العادية لـ DRF {field:[...]}/{detail}
 * والكائنات المتداخلة — بدلاً من ظهور [object Object].
 */
export const FIELD_LABELS_AR: Record<string, string> = {
  name_ar: 'الاسم', name_en: 'الاسم بالإنجليزية', name: 'الاسم', code: 'الكود', shift_type: 'نوع الوردية',
  start_time: 'وقت البداية', end_time: 'وقت النهاية', window_start: 'بداية نافذة الدخول', window_end: 'نهاية نافذة الدخول',
  min_hours: 'الحد الأدنى للساعات', grace_period_minutes: 'فترة السماح', grace_minutes: 'دقائق السماح',
  early_departure_minutes: 'الانصراف المبكر المسموح', break_duration_minutes: 'الاستراحة', required_work_hours: 'ساعات العمل',
  applicable_days: 'أيام التطبيق', color_code: 'اللون', is_active: 'نشط', shift_category: 'نوع الشيفت',
  off_weekdays: 'أيام الراحة', department: 'القسم', branch: 'الفرع', employee: 'الموظف', employee_id: 'الموظف',
  device_user_id: 'رقم المستخدم على الجهاز', device_user_ids: 'أرقام المستخدمين', ip_address: 'عنوان IP', port: 'المنفذ',
  serial_number: 'الرقم التسلسلي', password: 'كلمة المرور', username: 'اسم المستخدم', date: 'التاريخ',
  effective_from: 'ساري من', effective_to: 'ساري حتى', start_date: 'تاريخ البداية', end_date: 'تاريخ النهاية',
  multiplier: 'المعامل', leave_note: 'الإجازة / الملاحظة', file: 'الملف', non_field_errors: '',
};

export const fieldLabel = (k: string) => (k in FIELD_LABELS_AR ? FIELD_LABELS_AR[k] : k);

function toText(v: unknown): string {
  if (v == null) return '';
  if (typeof v === 'string') return v;
  if (typeof v === 'number' || typeof v === 'boolean') return String(v);
  if (Array.isArray(v)) return v.map(toText).filter(Boolean).join('، ');
  if (typeof v === 'object') {
    return Object.entries(v as Record<string, unknown>)
      .map(([k, x]) => { const t = toText(x); const l = fieldLabel(k); return l && !/^\d+$/.test(k) ? `${l}: ${t}` : t; })
      .filter(Boolean).join(' — ');
  }
  return '';
}

/** يُرجع {اسم الحقل: الرسالة} من جسم الخطأ (لعرض الخطأ تحت كل حقل). */
export function extractFieldErrors(data: unknown): Record<string, string> {
  if (!data || typeof data !== 'object' || Array.isArray(data)) return {};
  const o = data as Record<string, unknown>;
  const src = (o.errors && typeof o.errors === 'object' && !Array.isArray(o.errors) ? o.errors : o) as Record<string, unknown>;
  const out: Record<string, string> = {};
  for (const [k, v] of Object.entries(src)) {
    if (['success', 'status_code', 'message', 'detail', 'errors'].includes(k)) continue;
    const t = toText(v);
    if (t) out[k] = t;
  }
  return out;
}

/** رسالة عربية واحدة مقروءة لأي جسم خطأ. */
export function formatApiError(data: unknown, status?: number): string {
  if (data == null || data === '') return status ? `خطأ من الخادم (${status})` : 'تعذر الاتصال بالخادم';
  if (typeof data === 'string') return data.trim().startsWith('<') ? `خطأ من الخادم (${status ?? ''})` : data.slice(0, 300);
  if (typeof data !== 'object') return String(data);
  const o = data as Record<string, unknown>;
  const fields = extractFieldErrors(o);
  const parts = Object.entries(fields).map(([k, v]) => (fieldLabel(k) ? `${fieldLabel(k)}: ${v}` : v));
  if (parts.length) return parts.join(' | ');
  if (o.detail) return toText(o.detail);
  if (o.message) return toText(o.message);
  return status ? `خطأ من الخادم (${status})` : 'حدث خطأ غير متوقع';
}

/** خطأ يحمل أخطاء الحقول (يُرمى من request في api/imports.ts). */
export class ApiError extends Error {
  fields: Record<string, string>;
  status?: number;
  constructor(data: unknown, status?: number) {
    super(formatApiError(data, status));
    this.fields = extractFieldErrors(data);
    this.status = status;
  }
}
