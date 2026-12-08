/** واجهة الشيفتات والجداول الشهرية ونتائج الحساب الشهري (/api/schedules/). */
import { API_URL } from '@/store/api';
import { refreshToken, request, token } from './imports';

export type ShiftCategory = 'FIXED' | 'VARIABLE';
export interface ShiftType {
  id: number; name: string; shift_category: ShiftCategory; start_time: string; end_time: string;
  grace_minutes: number; off_weekdays: string; department: number | null; department_name: string;
  is_active: boolean; is_overnight: boolean; duration_minutes: number;
}
export interface Multiplier { id: number; name: string; kind: 'regular' | 'night' | 'friday' | 'other'; multiplier: string; is_active: boolean }
export interface Dept { id: number; name: string; code: string }
export interface GridEmployee { id: number; employee_id: string; name: string; device_user_id: number | null; fixed_shift: string }
export interface Entry { id?: number; employee: number; date: string; shift_type: number | null; shift_name?: string; leave_note: string }
export interface MonthlyGrid { year: number; month: number; days: number; employees: GridEmployee[]; entries: Entry[] }
export interface DayDetail {
  date: string; status: string; status_display: string; shift: string; check_in: string; check_out: string;
  late_minutes: number; early_minutes: number; overtime_minutes: number; note: string;
}
export interface CalcResult {
  id: number; employee: number; employee_name: string; employee_code: string; department_name: string;
  year: number; month: number; total_scheduled_days: number; total_present_days: number; total_absent_days: number;
  total_leave_days: number; total_overtime_minutes: number; total_late_minutes: number;
  total_early_departure_minutes: number; weighted_overtime_minutes: number; missing_checkout_days: number;
  overtime_breakdown: { regular?: number; night?: number; friday?: number }; calculated_at: string;
  daily_details?: DayDetail[];
}
export interface UploadResult {
  total_rows: number; saved: number; absent_cells: number; error_count: number; errors: { row: number; error: string }[];
}
export interface ScheduleMe { full_access: boolean; can_edit_shifts: boolean; today: string }

const json = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) });
const qs = (p: Record<string, string | number | undefined | null>) =>
  new URLSearchParams(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== '')
    .map(([k, v]) => [k, String(v)])).toString();

export const schedulesApi = {
  me: () => request<ScheduleMe>('/schedules/me/'),
  departments: () => request<Dept[]>('/schedules/departments/'),
  shifts: () => request<ShiftType[]>('/schedules/shifts/'),
  saveShift: (s: Partial<ShiftType>) => s.id
    ? request<ShiftType>(`/schedules/shifts/${s.id}/`, { method: 'PATCH', body: JSON.stringify(s) })
    : request<ShiftType>('/schedules/shifts/', json(s)),
  deleteShift: (id: number) => request<null>(`/schedules/shifts/${id}/`, { method: 'DELETE' }),
  multipliers: () => request<Multiplier[]>('/schedules/multipliers/'),
  saveMultiplier: (m: Partial<Multiplier>) => m.id
    ? request<Multiplier>(`/schedules/multipliers/${m.id}/`, { method: 'PATCH', body: JSON.stringify(m) })
    : request<Multiplier>('/schedules/multipliers/', json(m)),
  monthly: (p: { year: number; month: number; department_id?: number | '' }) =>
    request<MonthlyGrid>(`/schedules/monthly/?${qs(p)}`),
  saveCells: (entries: (Entry & { clear?: boolean })[]) =>
    request<{ saved: number; deleted: number; errors: { index: number; error: string }[] }>('/schedules/monthly/bulk/', json({ entries })),
  upload: (file: File) => {
    const fd = new FormData();
    fd.append('file', file);
    return request<UploadResult>('/schedules/monthly/upload/', { method: 'POST', body: fd });
  },
  assign: (body: { employee: number; shift_type: number; effective_from: string; effective_to?: string | null }) =>
    request<unknown>('/schedules/assignments/', json(body)),
  calculate: (body: { department_id?: number; employee_ids?: string[]; year: number; month: number }) =>
    request<{ count: number; results: CalcResult[] }>('/schedules/calculate/', json(body)),
  results: (p: { year: number; month: number; department_id?: number | ''; employee_id?: string; details?: 1 }) =>
    request<CalcResult[]>(`/schedules/results/?${qs(p)}`),
};

/** تنزيل ملف (Excel) مع التوكن. */
export async function downloadFile(path: string, filename: string, retry = true): Promise<void> {
  const r = await fetch(`${API_URL}${path}`, { headers: token() ? { Authorization: `Bearer ${token()}` } : {} });
  if (r.status === 401 && retry && (await refreshToken())) return downloadFile(path, filename, false);
  if (!r.ok) throw new Error(`تعذر التنزيل (${r.status})`);
  const url = URL.createObjectURL(await r.blob());
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

export const exportPath = (p: { year: number; month: number; department_id?: number | '' }) => `/schedules/results/export/?${qs(p)}`;
export const templatePath = (p: { year: number; month: number; department_id?: number | '' }) => `/schedules/monthly/template/?${qs(p)}`;

export const hm = (m: number) => `${Math.floor((m || 0) / 60)}:${String((m || 0) % 60).padStart(2, '0')}`;
export const MONTHS = ['يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو', 'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر'];
export const WEEKDAYS = ['الإثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد'];
