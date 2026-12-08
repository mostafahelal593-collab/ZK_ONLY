/** واجهة الإجازات والعطلات والتقويم وتبديل الورديات والتجميد اليومي. */
import { request } from './imports';

export interface Page<T> { count: number; results: T[] }
export type List<T> = Page<T> | T[];
export interface Holiday { id: number; name: string; date: string; is_recurring: boolean; holiday_type: 'official' | 'religious' | 'company'; holiday_type_display?: string }
export interface WeeklyOffRule { id: number; employee: number | null; employee_name?: string | null; department: number | null; department_name?: string | null; weekday: number; weekday_display?: string }
export interface LeaveType { id: number; name: string; max_days_per_year: number | null; is_paid: boolean; requires_approval: boolean; deduct_from_balance: boolean; is_active: boolean }
export interface Balance { id: number; employee: number; employee_name: string; employee_code: string; leave_type: number; leave_type_name: string; year: number; allocated: string; used: string; pending: string; remaining: string }
export interface LeaveReq {
  id: number; employee: number; employee_name: string; department_name: string | null; leave_type: number; leave_type_name: string;
  start_date: string; end_date: string; total_days: string; reason: string; status: 'pending' | 'approved' | 'rejected' | 'cancelled';
  status_display: string; approved_by_name: string | null; approved_at: string | null; rejection_reason: string; created_at: string;
}
export interface Override { id: number; employee: number; employee_name: string; start_date: string; end_date: string; new_shift: number; new_shift_name: string; reason: string; swapped_with: number | null; swapped_with_name: string | null; mirror_of: number | null; is_active: boolean; created_at: string }
export interface CalDay { date: string; weekday: number; kind: 'work' | 'holiday' | 'weekly_off' | 'leave' | 'leave_pending' | 'no_shift'; holiday: string | null; leave?: string; shift?: string; start_time?: string | null; end_time?: string | null; frozen?: boolean; source?: string }
export interface Calendar { year: number; month: number; employee: number | null; employee_name: string | null; days: CalDay[] }
export interface LeaveMe { employee_id: number | null; employee_name: string | null; is_admin: boolean; can_approve: boolean; full_access: boolean }
export interface PolicySettings { multi_device_merge_seconds: number; snapshot_hour: number; snapshot_minute: number; rest_day_overtime_kind: string; deduct_only_confirmed_shift: boolean; updated_at?: string }
export interface EmpOption { id: number; name_ar: string; employee_id: string }
export interface ShiftOption { id: number; name_ar: string; start_time: string | null; end_time: string | null }

export const WEEKDAYS = ['الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'];
export const WEEKDAYS_JS = ['الأحد', 'الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت'];

const qs = (p: Record<string, string | number | boolean | undefined | null>) =>
  new URLSearchParams(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== '')
    .map(([k, v]) => [k, String(v)])).toString();
const send = (method: string, body?: unknown): RequestInit => ({ method, body: body === undefined ? undefined : JSON.stringify(body) });
const save = <T extends { id?: number }>(base: string, o: Partial<T>) =>
  o.id ? request<T>(`${base}${o.id}/`, send('PATCH', o)) : request<T>(base, send('POST', o));
export const rows = <T,>(d: List<T> | undefined): T[] => (Array.isArray(d) ? d : d?.results || []);

export const leavesApi = {
  me: () => request<LeaveMe>('/leave-me/'),
  holidays: (year?: number) => request<List<Holiday>>(`/public-holidays/?${qs({ year, page_size: 500 })}`),
  saveHoliday: (h: Partial<Holiday>) => save<Holiday>('/public-holidays/', h),
  deleteHoliday: (id: number) => request<null>(`/public-holidays/${id}/`, send('DELETE')),
  weeklyOffs: () => request<List<WeeklyOffRule>>('/weekly-offs/?page_size=500'),
  saveWeeklyOff: (w: Partial<WeeklyOffRule>) => save<WeeklyOffRule>('/weekly-offs/', w),
  deleteWeeklyOff: (id: number) => request<null>(`/weekly-offs/${id}/`, send('DELETE')),
  leaveTypes: () => request<List<LeaveType>>('/leave-types/?page_size=200'),
  saveLeaveType: (t: Partial<LeaveType>) => save<LeaveType>('/leave-types/', t),
  balances: (p: { year?: number; department?: number | ''; employee?: number | ''; page?: number }) =>
    request<List<Balance>>(`/leave-balances/?${qs({ ...p, page_size: 100 })}`),
  employeeBalance: (employee_id: number | '', year: number) =>
    request<{ employee: number; employee_name: string; year: number; balances: Balance[] }>(`/leave-balances/employee/?${qs({ employee_id, year })}`),
  saveBalance: (b: Partial<Balance>) => save<Balance>('/leave-balances/', b),
  requests: (p: { status?: string; mine?: boolean; employee?: number | ''; page?: number }) =>
    request<List<LeaveReq>>(`/leave-requests/?${qs({ ...p, page_size: 50 })}`),
  createRequest: (r: { employee: number; leave_type: number; start_date: string; end_date: string; reason?: string; total_days?: string }) =>
    request<LeaveReq>('/leave-requests/', send('POST', r)),
  approve: (id: number) => request<LeaveReq>(`/leave-requests/${id}/approve/`, send('POST', {})),
  reject: (id: number, rejection_reason: string) => request<LeaveReq>(`/leave-requests/${id}/reject/`, send('POST', { rejection_reason })),
  cancel: (id: number) => request<LeaveReq>(`/leave-requests/${id}/cancel/`, send('POST', {})),
  calendar: (p: { year: number; month: number; employee_id?: number | '' }) => request<Calendar>(`/leave-calendar/?${qs(p)}`),
  overrides: (employee?: number | '') => request<List<Override>>(`/shift-overrides/?${qs({ employee, is_active: true, page_size: 200 })}`),
  createOverride: (o: { employee: number; start_date: string; end_date: string; new_shift: number; reason: string; swapped_with?: number | null }) =>
    request<Override>('/shift-overrides/', send('POST', o)),
  cancelOverride: (id: number) => request<null>(`/shift-overrides/${id}/`, send('DELETE')),
  settings: () => request<PolicySettings>('/policy-settings/'),
  saveSettings: (s: Partial<PolicySettings>) => request<PolicySettings>('/policy-settings/', send('PATCH', s)),
  searchEmployees: (search: string) => request<List<EmpOption>>(`/employees/?${qs({ search, page_size: 20 })}`),
  shifts: () => request<List<ShiftOption>>('/shifts/?page_size=200&is_active=true'),
};
