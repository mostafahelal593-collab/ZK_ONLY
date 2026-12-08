/** واجهات B3-B10: سياسات الخصم واعتمادها، الأذون، المرتبات، السلف، بوابة الموظف، الاعتراضات، اللوحة، الفروع، النسخ، الاستيراد، التدقيق. */
import { request } from './imports';
import { rows, type List } from './leaves';

export { rows };
export type Num = string | number;
export const qs = (p: Record<string, string | number | boolean | undefined | null>) =>
  new URLSearchParams(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== '')
    .map(([k, v]) => [k, String(v)])).toString();
const send = (method: string, body?: unknown): RequestInit => ({ method, body: body === undefined ? undefined : JSON.stringify(body) });
const post = (body?: unknown) => send('POST', body ?? {});
const save = <T extends { id?: number }>(base: string, o: Partial<T>) =>
  o.id ? request<T>(`${base}${o.id}/`, send('PATCH', o)) : request<T>(base, send('POST', o));
export const money = (v: Num | null | undefined) => Number(v || 0).toLocaleString('ar-EG', { minimumFractionDigits: 2, maximumFractionDigits: 2 });

// ------------------------------------------------------------ B3 الخصومات
export type VType = 'late' | 'early_leave' | 'absence' | 'admin';
export type Method = 'per_minute' | 'per_hour' | 'percentage' | 'fixed_amount' | 'tiered';
export interface Tier { up_to_minutes: number | null; method: Exclude<Method, 'tiered'>; value: Num }
export interface Policy {
  id?: number; name: string; level?: string; branch: number | null; department: number | null; shift: number | null; employee: number | null;
  branch_name?: string | null; department_name?: string | null; shift_name?: string | null; employee_name?: string | null;
  applies_to: VType[]; grace_minutes: number; grace_behavior: 'from_grace_end' | 'from_shift_start'; rounding_unit: 'minute' | 'quarter';
  multiplier: Num; deduction_method: Method; deduction_method_display?: string;
  per_minute_value: Num | null; per_hour_value: Num | null; percentage_value: Num | null; fixed_amount_value: Num | null; tiers: Tier[];
  max_daily_deduction: Num | null; max_monthly_deduction: Num | null; requires_hr_approval: boolean; is_active: boolean;
}
export interface PreviewResult { steps: string[]; deduction_amount: string; sentence: string }
export interface DeductionResult {
  id: number; employee: number; employee_name: string; employee_code: string; department_name: string | null; date: string;
  violation_type: VType; violation_type_display: string; raw_minutes: number; net_minutes: number; multiplied_minutes: number;
  steps: string[]; deduction_amount: string; status: string; status_display: string; review_note: string;
  reviewed_by_name: string | null; reviewed_at: string | null; policy_name: string | null;
}
export const VTYPES: { v: VType; l: string }[] = [{ v: 'late', l: 'تأخير' }, { v: 'early_leave', l: 'خروج مبكر' }, { v: 'absence', l: 'غياب' }, { v: 'admin', l: 'إداري' }];
export const METHODS: { v: Method; l: string }[] = [{ v: 'per_minute', l: 'بالدقيقة' }, { v: 'per_hour', l: 'بالساعة' },
  { v: 'percentage', l: 'نسبة من الراتب' }, { v: 'fixed_amount', l: 'مبلغ ثابت' }, { v: 'tiered', l: 'شرائح' }];

export const deductionsApi = {
  policies: () => request<Policy[]>('/deduction-policies/'),
  save: (p: Partial<Policy>) => save<Policy>('/deduction-policies/', p),
  remove: (id: number) => request<null>(`/deduction-policies/${id}/`, send('DELETE')),
  preview: (b: Record<string, unknown>) => request<PreviewResult>('/deduction-policies/preview/', post(b)),
  copy: (id: number, name?: string) => request<Policy>(`/deduction-policies/${id}/copy/`, post({ name })),
  applyTo: (id: number, department_ids: number[], branch_ids: number[]) =>
    request<Policy[]>(`/deduction-policies/${id}/apply-to/`, post({ department_ids, branch_ids })),
  results: (p: Record<string, string | number | undefined>) => request<List<DeductionResult>>(`/deduction-results/?${qs({ ...p, page_size: 100 })}`),
  summary: (p: Record<string, string | number | undefined>) => request<Record<string, { count: number; total: string }>>(`/deduction-results/summary/?${qs(p)}`),
  approve: (id: number, review_note: string) => request<DeductionResult>(`/deduction-results/${id}/approve/`, post({ review_note })),
  reject: (id: number, review_note: string) => request<DeductionResult>(`/deduction-results/${id}/reject/`, post({ review_note })),
};

// ------------------------------------------------------------ B4 الأذون
export type PType = 'late_in' | 'early_out' | 'hours_during_day';
export interface PermReq {
  id: number; employee: number; employee_name: string; permission_type: PType; permission_type_display: string; date: string;
  start_time: string | null; end_time: string | null; duration_minutes: number; reason: string; status: string; status_display: string;
  current_level: number; rejection_reason: string; approval_trail: { level: number; user: string; action: string; at: string; note?: string }[];
  created_at: string;
}
export interface PermBalance { employee: number; year: number; month: number; allocated_hours: string; used_hours: string; remaining_hours: string }
export interface PermSettings { id?: number; branch: number | null; department: number | null; max_monthly_permission_hours: Num; allow_late_in: boolean; allow_early_out: boolean; allow_hours_during_day: boolean; max_permission_per_day: number }
export interface ApprovalSetting { id?: number; request_type: 'leave' | 'permission' | 'shift_override'; level_1_role: string; level_2_role: string; auto_approve_after_hours: number | null }
export const PTYPES: { v: PType; l: string }[] = [{ v: 'late_in', l: 'إذن تأخير' }, { v: 'early_out', l: 'خروج مبكر' }, { v: 'hours_during_day', l: 'ساعات خلال اليوم' }];
export const ROLES = [{ v: 'dept_manager', l: 'رئيس القسم' }, { v: 'branch_manager', l: 'مدير الفرع' }, { v: 'hr_manager', l: 'مدير الموارد البشرية' },
  { v: 'hr_employee', l: 'موظف الموارد البشرية' }, { v: 'super_admin', l: 'مدير النظام' }];

export const permitsApi = {
  requests: (p: Record<string, string | number | boolean | undefined>) => request<List<PermReq>>(`/permission-requests/?${qs({ ...p, page_size: 100 })}`),
  create: (b: Record<string, unknown>) => request<PermReq>('/permission-requests/', post(b)),
  approve: (id: number, note: string) => request<PermReq>(`/permission-requests/${id}/approve/`, post({ note })),
  reject: (id: number, rejection_reason: string) => request<PermReq>(`/permission-requests/${id}/reject/`, post({ rejection_reason })),
  cancel: (id: number) => request<PermReq>(`/permission-requests/${id}/cancel/`, post()),
  balance: (p: { employee_id?: number | ''; year: number; month: number }) => request<PermBalance>(`/permission-balances/employee/?${qs(p)}`),
  settings: () => request<PermSettings[]>('/permission-settings/'),
  saveSettings: (s: Partial<PermSettings>) => save<PermSettings>('/permission-settings/', s),
  removeSettings: (id: number) => request<null>(`/permission-settings/${id}/`, send('DELETE')),
  approvals: () => request<ApprovalSetting[]>('/approval-settings/'),
  saveApproval: (s: Partial<ApprovalSetting>) => save<ApprovalSetting>('/approval-settings/', s),
};

// ------------------------------------------------------------ B5 المرتبات
export interface PayrollRow {
  id: number; employee: number; employee_name: string; employee_code: string; department_name: string; year: number; month: number;
  basic_salary: string; total_allowances: string; gross_salary: string; total_deductions: string; net_salary: string;
  overtime_hours: string; overtime_value: string; status: string; status_display: string; is_locked: boolean; approved_at: string | null;
}
export interface PayItem { id: number; item_type: string; item_type_display: string; description: string; amount: string; is_auto: boolean; is_earning: boolean; is_locked: boolean; created_by_name: string }
export interface PayrollDetail extends PayrollRow {
  items: PayItem[]; calculation_details: { overtime?: { kind: string; minutes: number; multiplier: string; value: string }[]; [k: string]: unknown };
  approved_by_name: string; locked_at: string | null; locked_by_name: string; branch_name: string; position_name: string;
  earnings?: PayItem[]; deductions?: PayItem[];
}
export interface MonthSummary { count: number; gross: string; deductions: string; net: string; month_locked: boolean; [k: string]: unknown }
export interface SalaryStructure {
  id?: number; employee: number; employee_name?: string; employee_code?: string; department_name?: string; basic_salary: Num;
  housing_allowance: Num; transport_allowance: Num; meal_allowance: Num; other_allowances: { name: string; amount: Num }[];
  daily_hours: Num; effective_from: string; branch: number | null; total_allowances?: string; hour_value?: string;
}
export interface PayrollSettings { month_days_divisor: number; default_daily_hours: Num; deduct_unpaid_leave: boolean; include_overtime: boolean }
export interface Advance {
  id: number; employee: number; employee_name: string; department_name: string; amount: string; date: string; reason: string;
  installment_months: number; monthly_installment: string; remaining_amount: string; start_year: number; start_month: number;
  status: string; status_display: string; paid_amount: string; remaining_installments: number;
  schedule: { year: number; month: number; amount: string; status: 'paid' | 'deducted' | 'due' }[];
}
export const ITEM_TYPES = [
  { v: 'bonus', l: 'حافز/مكافأة', earn: true }, { v: 'commission', l: 'عمولة', earn: true }, { v: 'settlement', l: 'تسوية', earn: true },
  { v: 'allowance', l: 'بدل', earn: true }, { v: 'end_of_service', l: 'مكافأة نهاية خدمة', earn: true },
  { v: 'deduction_admin', l: 'خصم إداري', earn: false }, { v: 'other_deduction', l: 'خصم أخرى', earn: false }];

export const payrollApi = {
  month: (y: number, m: number, department_id?: number | '') => request<{ summary: MonthSummary; results: PayrollRow[] }>(`/payroll/${y}/${m}/?${qs({ department_id })}`),
  calculate: (b: { year: number; month: number; department_id?: number | null; employee_id?: number }) => request<{ calculated: number; skipped_locked: unknown[]; errors?: unknown[] }>('/payroll/calculate/', post(b)),
  approveAll: (y: number, m: number) => request<{ done: number }>(`/payroll/${y}/${m}/approve-all/`, post()),
  lockAll: (y: number, m: number) => request<{ done: number }>(`/payroll/${y}/${m}/lock-all/`, post()),
  detail: (id: number) => request<PayrollDetail>(`/payroll/${id}/`),
  byEmployee: (emp: number, y: number, m: number) => request<PayrollDetail>(`/payroll/${emp}/${y}/${m}/`),
  payslip: (id: number) => request<PayrollDetail>(`/payroll/${id}/payslip/`),
  addItem: (id: number, b: { item_type: string; description: string; amount: Num }) => request<PayrollDetail>(`/payroll/${id}/items/`, post(b)),
  deleteItem: (itemId: number) => request<unknown>(`/payroll/items/${itemId}/`, send('DELETE')),
  approve: (id: number) => request<PayrollDetail>(`/payroll/${id}/approve/`, post()),
  lock: (id: number) => request<PayrollDetail>(`/payroll/${id}/lock/`, post()),
  reopen: (id: number, reason: string) => request<PayrollDetail>(`/payroll/${id}/reopen/`, post({ reason })),
  structures: (p: Record<string, string | number | undefined>) => request<List<SalaryStructure>>(`/salary-structures/?${qs({ ...p, page_size: 100 })}`),
  saveStructure: (s: Partial<SalaryStructure>) => save<SalaryStructure>('/salary-structures/', s),
  removeStructure: (id: number) => request<null>(`/salary-structures/${id}/`, send('DELETE')),
  setMonthlySalary: (empId: number, monthly_salary: Num) => request<unknown>(`/employees/${empId}/`, send('PATCH', { monthly_salary })),
  settings: () => request<PayrollSettings>('/payroll-settings/'),
  saveSettings: (s: Partial<PayrollSettings>) => request<PayrollSettings>('/payroll-settings/', post(s)),
  advances: (status: string) => request<List<Advance>>(`/advances/?${qs({ status, page_size: 200 })}`),
  createAdvance: (b: Record<string, unknown>) => request<Advance>('/advances/', post(b)),
  cancelAdvance: (id: number) => request<Advance>(`/advances/${id}/`, send('PATCH', { status: 'cancelled' })),
};

// ------------------------------------------------------------ B6 البوابة والاعتراضات
export interface Portal {
  employee: { id: number; name: string; code: string; department: string; branch: string } | null; year: number; month: number;
  attendance: { date: string; status: string; status_display: string; shift: string; check_in: string | null; check_out: string | null; late_minutes: number; early_minutes: number; overtime_minutes: number }[];
  deductions: { id: number; date: string; violation: string; minutes: number; amount: string; status: string; status_display: string }[];
  leave_balances: { leave_type: string; allocated: string; used: string; pending: string; remaining: string }[];
  leave_requests: { id: number; type: string; from: string; to: string; days: string; status: string; status_display: string }[];
  permission_requests: { id: number; type: string; date: string; minutes: number; status: string; status_display: string }[];
  payrolls: { id: number; year: number; month: number; net: string; status: string; status_display: string }[];
  totals: { late_minutes: number; absent_days: number; deductions_approved: string; deductions_pending: string };
}
export interface Objection {
  id: number; employee: number; employee_name: string; employee_code: string; department_name: string; objection_type: string;
  objection_type_display: string; date: string; description: string; attachment: string | null; status: string; status_display: string;
  reviewed_by_name: string; reviewed_at: string | null; review_note: string; held_deductions: number[]; created_at: string;
}
export const OTYPES = [{ v: 'missing_punch', l: 'بصمة غير مسجلة' }, { v: 'wrong_late', l: 'تأخير غير صحيح' },
  { v: 'undeserved_deduction', l: 'خصم غير مستحق' }, { v: 'wrong_absence', l: 'غياب مسجل بالخطأ' }];

export const portalApi = {
  me: (y: number, m: number, employee_id?: number) => request<Portal>(`/my-portal/?${qs({ year: y, month: m, employee_id })}`),
  objections: (p: Record<string, string | undefined>) => request<List<Objection>>(`/objections/?${qs({ ...p, page_size: 100 })}`),
  createObjection: (fd: FormData) => request<Objection>('/objections/', { method: 'POST', body: fd }),
  accept: (id: number, b: { note: string; check_in_time?: string; check_out_time?: string }) => request<Objection>(`/objections/${id}/accept/`, post(b)),
  reject: (id: number, note: string) => request<Objection>(`/objections/${id}/reject/`, post({ note })),
};

// ------------------------------------------------------------ B7/B8 اللوحة والفروع
export interface AdminDash {
  kpi: Record<'total' | 'present_now' | 'present_today' | 'absent' | 'late' | 'on_leave' | 'pending_permissions' | 'pending_deductions' | 'pending_objections', number>;
  trend: { date: string; rate: number; present: number }[];
  top_late: { employee_id: number; name: string; minutes: number; days: number }[];
  last_punches: { id: number; employee: string; time: string; device: string; punch_type: string }[];
  notifications: { id: number; title: string; body: string; link: string; is_read: boolean; created_at: string }[];
  new_permissions: { id: number; employee: string; type: string; date: string }[];
  new_objections: { id: number; employee: string; type: string; date: string }[];
}
export interface BranchSummary {
  id: number; name: string; code: string; address: string; manager: string; company: string; default_policy: string; employees: number;
  departments: number; present_days: number; absent_days: number; late_days: number; late_minutes: number; overtime_hours: number;
  attendance_rate: number; approved_deductions: string; payroll_net: string;
}
export interface BranchOpt { id: number; name_ar: string; code: string }
export const orgApi = {
  dashboard: (branch?: number | '') => request<AdminDash>(`/dashboard/admin/?${qs({ branch })}`),
  branchesSummary: (y: number, m: number) => request<{ branches: BranchSummary[] }>(`/branches-summary/?${qs({ year: y, month: m })}`),
  branches: () => request<List<BranchOpt>>('/branches/?page_size=200'),
};

// ------------------------------------------------------------ B9/B10 النظام
export interface ImportRow { row: number; name_ar: string; device_user_id: number | null; department: string; branch: string; shift: string; monthly_salary: string; national_id: string; phone: string; errors: string[]; ok: boolean }
export interface AuditRow { id: number; user: number | null; username?: string; user_name?: string; action: string; model_name: string; object_id: string | number | null; description?: string; previous_data: unknown; new_data: unknown; timestamp: string; ip_address?: string }
export const systemApi = {
  backups: () => request<{ dir: string; backups: { name: string; size: number; created: string }[] }>('/system/backups/'),
  createBackup: () => request<{ name: string; size: number }>('/system/backups/', post()),
  importPreview: (file: File) => { const fd = new FormData(); fd.append('file', file); return request<{ rows: ImportRow[]; valid: number; invalid: number }>('/employees-import/preview/', { method: 'POST', body: fd }); },
  importCommit: (rowsIn: ImportRow[]) => request<{ created: number; failed: number; created_rows: { row: number; code: string; name: string }[]; failed_rows: { row: number; name: string; errors: string[] }[] }>('/employees-import/commit/', post({ rows: rowsIn })),
  audit: (p: Record<string, string | number | undefined>) => request<{ count: number; results: AuditRow[] }>(`/audit-logs/?${qs({ ...p, page_size: 50 })}`),
};
