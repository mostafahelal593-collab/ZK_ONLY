/** واجهة استيراد قاعدة بيانات ZK (Att2000 / ZKTime). الرفع عبر XHR لعرض نسبة التقدم. */
import { store } from '@/store';
import { API_URL } from '@/store/api';
import { logout, setCredentials } from '@/store/authSlice';

export type ImportStatus = 'pending' | 'previewing' | 'ready' | 'running' | 'completed' | 'failed';
export type Counters = Record<string, Record<string, number>>;
export interface ImportError { step: string; row?: number | null; message: string }
export interface ImportPreview {
  tables: { name: string; rows: number | null }[];
  summary: { departments: number; users: number; templates: number; faces: number; devices: number; logs: number };
  sample_departments: { id: string; name: string; parent: string }[];
  sample_users: { badge: string; name: string; department_id: string; title: string }[];
  machines: { name: string; ip: string; port: string; serial: string; machine_number: string; has_password: boolean }[];
  missing_tables: string[];
  is_valid: boolean;
}
export interface ImportJob {
  id: number; original_name: string; file_size: number; status: ImportStatus; status_display: string;
  options: Partial<ImportOptions>; preview: ImportPreview | Record<string, never>; counters: Counters;
  errors: ImportError[]; error_count?: number; log: { timings?: Record<string, number>; error_count?: number }[];
  progress: number; current_step: string; started_at: string | null; finished_at: string | null;
  created_at: string; created_by_name: string | null; duration_seconds: number | null;
}
export interface ImportOptions {
  branch_id: number | null; import_logs: boolean; import_templates: boolean; import_positions: boolean;
  import_devices: boolean; update_existing: boolean; date_from: string | null; date_to: string | null;
}

export const token = () => store.getState().auth.access;

export async function refreshToken(): Promise<boolean> {
  const refresh = store.getState().auth.refresh;
  if (!refresh) return false;
  const r = await fetch(`${API_URL}/auth/refresh/`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh }),
  });
  if (!r.ok) { store.dispatch(logout()); return false; }
  const d = await r.json();
  store.dispatch(setCredentials({ access: d.access, refresh: d.refresh }));
  return true;
}

function errorText(d: unknown, status: number): string {
  if (!d) return `خطأ من الخادم (${status})`;
  if (typeof d === 'string') return d.slice(0, 300);
  const o = d as Record<string, unknown>;
  if (o.detail) return String(o.detail);
  return Object.entries(o).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(' ') : v}`).join(' | ');
}

export async function request<T>(path: string, init: RequestInit = {}, retry = true): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Accept-Language', 'ar');
  if (token()) headers.set('Authorization', `Bearer ${token()}`);
  if (init.body && !(init.body instanceof FormData)) headers.set('Content-Type', 'application/json');
  const r = await fetch(`${API_URL}${path}`, { ...init, headers });
  if (r.status === 401 && retry && (await refreshToken())) return request<T>(path, init, false);
  const text = await r.text();
  let data: unknown = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = text; }
  if (!r.ok) throw new Error(errorText(data, r.status));
  return data as T;
}

export const uploadZkFile = (file: File, onProgress: (p: number) => void): Promise<ImportJob> => {
  const send = (retry: boolean): Promise<ImportJob> => new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', `${API_URL}/zk-import/jobs/upload/`);
    if (token()) xhr.setRequestHeader('Authorization', `Bearer ${token()}`);
    xhr.setRequestHeader('Accept-Language', 'ar');
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100)); };
    xhr.onerror = () => reject(new Error('انقطع الاتصال أثناء رفع الملف'));
    xhr.onload = async () => {
      let data: unknown = null;
      try { data = JSON.parse(xhr.responseText); } catch { data = xhr.responseText; }
      if (xhr.status === 401 && retry && (await refreshToken())) { resolve(send(false)); return; }
      if (xhr.status === 413) { reject(new Error('حجم الملف أكبر من الحد المسموح على الخادم (1GB)')); return; }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as ImportJob);
      else reject(new Error(errorText(data, xhr.status)));
    };
    const fd = new FormData();
    fd.append('file', file);
    xhr.send(fd);
  });
  return send(true);
};

export const previewImport = (jobId: number) => request<ImportJob>(`/zk-import/jobs/${jobId}/preview/`);
export const startImport = (jobId: number, options: ImportOptions) =>
  request<ImportJob>(`/zk-import/jobs/${jobId}/start/`, { method: 'POST', body: JSON.stringify(options) });
export const getImportStatus = (jobId: number) => request<ImportJob>(`/zk-import/jobs/${jobId}/status/`);
export const getImportJob = (jobId: number) => request<ImportJob>(`/zk-import/jobs/${jobId}/`);
export const listImportJobs = async (): Promise<ImportJob[]> => {
  const d = await request<{ results: ImportJob[] } | ImportJob[]>('/zk-import/jobs/?page_size=50');
  return Array.isArray(d) ? d : d.results;
};
