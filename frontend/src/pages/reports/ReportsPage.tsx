import { useEffect, useMemo, useState } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import clsx from 'clsx';
import toast from 'react-hot-toast';
import { Download, FileSpreadsheet, FileText, Search } from 'lucide-react';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import { API_URL, Any, useBranchesQuery, useDepartmentsQuery, useEmployeesQuery } from '@/store/api';
import { logout, setCredentials } from '@/store/authSlice';
import type { RootState } from '@/store';
import { formatApiError } from '@/utils/apiErrors';

/** أنواع التقارير الـ 13 المدعومة في الـ backend (/api/reports/{type}/) */
export const REPORT_TYPES = [
  { key: 'daily_attendance', label: 'الحضور اليومي' },
  { key: 'monthly_summary', label: 'الملخص الشهري' },
  { key: 'absence', label: 'الغياب' },
  { key: 'lateness', label: 'التأخيرات' },
  { key: 'overtime', label: 'العمل الإضافي' },
  { key: 'deduction_summary', label: 'الخصومات' },
  { key: 'attendance_by_department', label: 'حسب القسم' },
  { key: 'attendance_by_branch', label: 'حسب الفرع' },
  { key: 'employee_leave', label: 'الإجازات' },
  { key: 'shift_compliance', label: 'الالتزام بالورديات' },
  { key: 'device_sync', label: 'مزامنة الأجهزة' },
  { key: 'manual_review', label: 'المراجعة اليدوية' },
  { key: 'employee_detail', label: 'تفاصيل موظف' },
] as const;
type ReportKey = (typeof REPORT_TYPES)[number]['key'];

interface ReportColumn { key: string; label: string }
interface ReportData { title?: string; columns: ReportColumn[]; rows: Record<string, unknown>[]; summary?: Record<string, unknown> }

const PAGE_SIZE = 20;
const pad = (n: number) => String(n).padStart(2, '0');
const iso = (d: Date) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const monthBounds = () => {
  const now = new Date();
  return { start: iso(new Date(now.getFullYear(), now.getMonth(), 1)), end: iso(new Date(now.getFullYear(), now.getMonth() + 1, 0)) };
};
const fmtCell = (v: unknown) => (v === null || v === undefined || v === '' ? '—' : typeof v === 'object' ? JSON.stringify(v) : String(v));

export default function ReportsPage() {
  const dispatch = useDispatch();
  const { access, refresh } = useSelector((s: RootState) => s.auth);
  const [type, setType] = useState<ReportKey>('daily_attendance');
  const [{ start, end }] = useState(monthBounds);
  const [startDate, setStartDate] = useState(start);
  const [endDate, setEndDate] = useState(end);
  const [branch, setBranch] = useState('');
  const [department, setDepartment] = useState('');
  const [employee, setEmployee] = useState('');
  const [data, setData] = useState<ReportData | null>(null);
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState<'excel' | 'pdf' | null>(null);
  const [page, setPage] = useState(1);

  const { data: branches } = useBranchesQuery();
  const { data: depts } = useDepartmentsQuery(branch ? { branch } : undefined);
  const { data: emps } = useEmployeesQuery({ page_size: 200, branch: branch || undefined, department: department || undefined });

  const query = useMemo(() => {
    const p = new URLSearchParams({ start_date: startDate, end_date: endDate });
    if (branch) p.set('branch', branch);
    if (department) p.set('department', department);
    if (employee) p.set('employee', employee);
    return p;
  }, [startDate, endDate, branch, department, employee]);

  /** fetch مع Authorization: Bearer وتجديد التوكن تلقائياً عند 401 */
  const authFetch = async (url: string): Promise<Response> => {
    const call = (token: string | null) =>
      fetch(url, { headers: { ...(token ? { Authorization: `Bearer ${token}` } : {}), 'Accept-Language': 'ar' } });
    const token = access || localStorage.getItem('access');
    let res = await call(token);
    if (res.status === 401 && refresh) {
      const r = await fetch(`${API_URL}/auth/refresh/`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ refresh }),
      });
      const j = r.ok ? await r.json() : null;
      if (j?.access) {
        dispatch(setCredentials({ access: j.access, refresh: j.refresh }));
        res = await call(j.access);
      } else dispatch(logout());
    }
    return res;
  };

  const errorText = async (res: Response) => {
    try { return formatApiError(await res.json(), res.status); } catch { return `خطأ ${res.status}`; }
  };

  const loadData = async () => {
    if (type === 'employee_detail' && !employee) { toast.error('اختر موظفاً لعرض تقرير التفاصيل'); return; }
    if (startDate > endDate) { toast.error('تاريخ "من" يجب أن يسبق تاريخ "إلى"'); return; }
    setLoading(true);
    try {
      const res = await authFetch(`${API_URL}/reports/${type}/data/?${query}`);
      if (!res.ok) throw new Error(await errorText(res));
      setData(await res.json());
      setPage(1);
    } catch (e) {
      setData(null);
      toast.error((e as Error).message || 'تعذر جلب البيانات');
    } finally { setLoading(false); }
  };

  const exportFile = async (format: 'excel' | 'pdf') => {
    if (type === 'employee_detail' && !employee) { toast.error('اختر موظفاً أولاً'); return; }
    setExporting(format);
    try {
      const p = new URLSearchParams(query); p.set('format', format);
      const res = await authFetch(`${API_URL}/reports/${type}/export/?${p}`);
      if (!res.ok) throw new Error(await errorText(res));
      const blob = await res.blob();
      const cd = res.headers.get('Content-Disposition') || '';
      const name = /filename="?([^"]+)"?/.exec(cd)?.[1] || `${type}_${startDate}_${endDate}.${format === 'excel' ? 'xlsx' : 'pdf'}`;
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url; a.download = name;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
      toast.success('تم تنزيل الملف');
    } catch (e) {
      toast.error((e as Error).message || 'تعذر التصدير');
    } finally { setExporting(null); }
  };

  // عند تغيير نوع التقرير نمسح النتائج السابقة
  useEffect(() => { setData(null); setPage(1); }, [type]);

  const rows = data?.rows || [];
  const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const pageRows = rows.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);
  const selectCls = 'input';

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-extrabold text-primary">التقارير</h1>
        <div className="flex gap-2">
          <button onClick={() => exportFile('excel')} disabled={!!exporting}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-white font-semibold bg-emerald-600 hover:bg-emerald-700 disabled:opacity-60">
            <FileSpreadsheet size={16} /> {exporting === 'excel' ? 'جاري التصدير...' : 'تصدير Excel'}
          </button>
          <button onClick={() => exportFile('pdf')} disabled={!!exporting}
            className="inline-flex items-center gap-2 px-4 py-2 rounded-xl text-white font-semibold bg-red-600 hover:bg-red-700 disabled:opacity-60">
            <FileText size={16} /> {exporting === 'pdf' ? 'جاري التصدير...' : 'تصدير PDF'}
          </button>
        </div>
      </div>

      {/* A. التبويبات */}
      <div className="bg-white rounded-2xl shadow-sm p-2 overflow-x-auto">
        <div className="flex gap-1 min-w-max">
          {REPORT_TYPES.map((r) => (
            <button key={r.key} onClick={() => setType(r.key)}
              className={clsx('px-4 py-2 rounded-xl text-sm font-semibold whitespace-nowrap transition',
                type === r.key ? 'bg-[#0A1F5C] text-white shadow' : 'text-slate-600 hover:bg-[#F5F7FA] hover:text-[#0078D7]')}>
              {r.label}
            </button>
          ))}
        </div>
      </div>

      {/* B. الفلاتر */}
      <div className="bg-white rounded-2xl shadow-sm p-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-6 items-end">
        <div>
          <label className="label">من</label>
          <input type="date" className={selectCls} value={startDate} onChange={(e) => setStartDate(e.target.value)} />
        </div>
        <div>
          <label className="label">إلى</label>
          <input type="date" className={selectCls} value={endDate} onChange={(e) => setEndDate(e.target.value)} />
        </div>
        <div>
          <label className="label">الفرع</label>
          <select className={selectCls} value={branch} onChange={(e) => { setBranch(e.target.value); setDepartment(''); setEmployee(''); }}>
            <option value="">الكل</option>
            {branches?.results?.map((b: Any) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}
          </select>
        </div>
        <div>
          <label className="label">القسم</label>
          <select className={selectCls} value={department} onChange={(e) => { setDepartment(e.target.value); setEmployee(''); }}>
            <option value="">الكل</option>
            {depts?.results?.map((d: Any) => <option key={d.id} value={d.id}>{d.name_ar}</option>)}
          </select>
        </div>
        <div>
          <label className="label">الموظف{type === 'employee_detail' && <span className="text-red-600"> *</span>}</label>
          <select className={selectCls} value={employee} onChange={(e) => setEmployee(e.target.value)}>
            <option value="">الكل</option>
            {emps?.results?.map((e: Any) => <option key={e.id} value={e.id}>{e.employee_id} - {e.name_ar}</option>)}
          </select>
        </div>
        <button onClick={loadData} disabled={loading}
          className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl text-white font-semibold bg-[#0078D7] hover:bg-[#0A1F5C] disabled:opacity-60">
          <Search size={16} /> جلب البيانات
        </button>
      </div>

      {/* ملخص */}
      {data?.summary && Object.keys(data.summary).length > 0 && (
        <div className="flex flex-wrap gap-2">
          {Object.entries(data.summary).map(([k, v]) => (
            <span key={k} className="px-3 py-1.5 rounded-full bg-[#00AEEF]/10 text-[#0A1F5C] text-sm font-semibold">
              {k === 'total_rows' ? 'عدد الصفوف' : k}: {fmtCell(v)}
            </span>
          ))}
        </div>
      )}

      {/* C. الجدول */}
      <div className="bg-white rounded-2xl shadow-sm overflow-hidden">
        {loading ? <LoadingSpinner /> : !data ? (
          <div className="py-16 text-center text-slate-400">
            <Download className="mx-auto mb-2" /> اختر الفلاتر ثم اضغط «جلب البيانات»
          </div>
        ) : rows.length === 0 ? (
          <div className="py-16 text-center text-slate-500 font-semibold">لا توجد بيانات</div>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="min-w-full text-sm">
                <thead>
                  <tr className="bg-[#0A1F5C] text-white">
                    {data.columns.map((c) => <th key={c.key} className="px-4 py-3 text-start font-semibold whitespace-nowrap">{c.label}</th>)}
                  </tr>
                </thead>
                <tbody>
                  {pageRows.map((r, i) => (
                    <tr key={i} className={clsx('border-b border-slate-100 hover:bg-[#F5F7FA]', i % 2 && 'bg-slate-50/50')}>
                      {data.columns.map((c) => <td key={c.key} className="px-4 py-2.5 whitespace-nowrap">{fmtCell(r[c.key])}</td>)}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between p-3 text-sm text-slate-600">
              <span>إجمالي {rows.length} صف — صفحة {page} من {pages}</span>
              <div className="flex gap-2">
                <button className="px-3 py-1.5 rounded-lg border disabled:opacity-40" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>السابق</button>
                <button className="px-3 py-1.5 rounded-lg border disabled:opacity-40" disabled={page >= pages} onClick={() => setPage((p) => p + 1)}>التالي</button>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
