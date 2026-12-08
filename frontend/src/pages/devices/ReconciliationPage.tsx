import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { ListChecks, RefreshCw, Link2, Download, Clock, CalendarRange, RotateCcw, CheckCircle2 } from 'lucide-react';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import {
  useDeviceReconciliationQuery, useEmployeesQuery, useMatchDeviceUserMutation, usePullLogsMutation,
  useReconciliationSummaryQuery, useReprocessDeviceMutation, useReprocessRangeMutation, useUnmatchedUsersQuery, type Any,
} from '@/store/api';
import { fmtDateTime } from '@/utils/dateUtils';
import { apiError, apiFieldErrors } from '@/utils/formatters';

const STATUS: { key: string; label: string; cls: string }[] = [
  { key: '', label: 'الكل', cls: 'bg-slate-100 text-slate-700' },
  { key: 'matched', label: 'معالج', cls: 'bg-green-100 text-green-700' },
  { key: 'unmatched', label: 'معلّق', cls: 'bg-amber-100 text-amber-800' },
  { key: 'duplicate', label: 'مكرر', cls: 'bg-sky-100 text-sky-700' },
  { key: 'failed', label: 'فاشل', cls: 'bg-red-100 text-red-700' },
];
const statusOf = (k: string) => STATUS.find((s) => s.key === k) || STATUS[0];
const n = (v: unknown) => (typeof v === 'number' ? v.toLocaleString('en-US') : '—');

function Kpi({ label, value, cls, hint }: { label: string; value: unknown; cls: string; hint?: string }) {
  return (
    <div className={`rounded-xl p-3 ${cls}`} title={hint}>
      <div className="text-xs opacity-80">{label}</div>
      <div className="text-xl font-extrabold">{n(value)}</div>
    </div>
  );
}

function MatchRow({ deviceId, row }: { deviceId: number; row: Any }) {
  const [q, setQ] = useState('');
  const [emp, setEmp] = useState('');
  const [err, setErr] = useState<Record<string, string>>({});
  const { data: emps } = useEmployeesQuery({ search: q || undefined, page_size: 20 }, { skip: q.trim().length < 2 });
  const [match, { isLoading }] = useMatchDeviceUserMutation();
  const submit = async () => {
    setErr({});
    try {
      const r = await match({ id: deviceId, device_user_id: Number(row.device_user_id), employee_id: Number(emp) }).unwrap();
      toast.success(r?.detail || 'تم الربط');
    } catch (e) { setErr(apiFieldErrors(e)); toast.error(apiError(e)); }
  };
  return (
    <tr className="border-t align-top">
      <td className="p-2 font-mono" dir="ltr">{row.device_user_id}</td>
      <td className="p-2">{n(row.records)}</td>
      <td className="p-2 text-xs">{fmtDateTime(row.first)}<br />{fmtDateTime(row.last)}</td>
      <td className="p-2 min-w-[260px]">
        <input className="input text-sm mb-1" placeholder="ابحث باسم الموظف أو كوده (حرفين على الأقل)" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input text-sm" value={emp} onChange={(e) => setEmp(e.target.value)}>
          <option value="">— اختر الموظف —</option>
          {(emps?.results || []).map((e: Any) => (
            <option key={e.id} value={e.id}>{e.name_ar} ({e.employee_id}){e.device_user_id ? ` — مربوط برقم ${e.device_user_id}` : ''}</option>
          ))}
        </select>
        {(err.employee_id || err.device_user_id) && <p className="text-xs text-red-600 mt-1">{err.employee_id || err.device_user_id}</p>}
      </td>
      <td className="p-2">
        <button className="btn-primary text-xs" disabled={!emp || isLoading} onClick={submit}><Link2 size={14} />ربط ومعالجة</button>
      </td>
    </tr>
  );
}

export default function ReconciliationPage() {
  const { data: summaries, isLoading, refetch } = useReconciliationSummaryQuery();
  const [deviceId, setDeviceId] = useState<number | null>(null);
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const [fromDate, setFromDate] = useState('');
  const [toDate, setToDate] = useState('');
  const pageSize = 50;
  useEffect(() => { if (!deviceId && summaries?.length) setDeviceId(summaries[0].device_id); }, [summaries, deviceId]);
  useEffect(() => { setPage(1); }, [status, deviceId, fromDate, toDate]);

  const { data: rec, isFetching } = useDeviceReconciliationQuery(
    { id: deviceId || 0, status: status || undefined, from_date: fromDate || undefined, to_date: toDate || undefined, page, page_size: pageSize }, { skip: !deviceId });
  const { data: unmatched } = useUnmatchedUsersQuery(deviceId || 0, { skip: !deviceId });
  const [reprocess, { isLoading: processing }] = useReprocessDeviceMutation();
  const [pullLogs, { isLoading: pulling }] = usePullLogsMutation();
  const [reprocessRange, { isLoading: rangeProcessing }] = useReprocessRangeMutation();
  const rangeOk = !!fromDate && !!toDate && fromDate <= toDate;

  const s: Any = rec?.summary || summaries?.find((x) => x.device_id === deviceId) || {};
  const pages = Math.max(1, Math.ceil((rec?.count || 0) / pageSize));

  const doProcess = async () => {
    if (!deviceId) return;
    try { const r = await reprocess({ id: deviceId }).unwrap(); toast.success(r?.detail || 'تمت المعالجة'); } catch (e) { toast.error(apiError(e)); }
  };
  const doFull = async () => {
    if (!deviceId || !confirm('قراءة كاملة لكل السجلات المخزنة على الجهاز؟ قد تستغرق عدة دقائق. السجلات الموجودة لن تتكرر.')) return;
    try {
      const r = await pullLogs({ id: deviceId, full: true }).unwrap();
      toast.success(`قراءة كاملة: ${n(r?.records_fetched)} سجل — جديد ${n(r?.records_new)}، مكرر ${n(r?.records_duplicate)}، فاشل ${n(r?.records_failed)}`);
    } catch (e) { toast.error((e as Any)?.data?.error_message || apiError(e)); }
  };

  const doRangePull = async () => {
    if (!deviceId || !rangeOk) return;
    try {
      const r = await pullLogs({ id: deviceId, mode: 'range', from_date: fromDate, to_date: toDate }).unwrap();
      toast.success(`سحب الفترة: ${n(r?.records_fetched)} سجل — جديد ${n(r?.records_new)}، مكرر ${n(r?.records_duplicate)}، فاشل ${n(r?.records_failed)}`);
    } catch (e) { toast.error((e as Any)?.data?.error_message || apiError(e)); }
  };
  const doRangeReprocess = async () => {
    if (!deviceId || !rangeOk) return;
    if (!confirm(`إعادة المعالجة بالكامل للفترة ${fromDate} → ${toDate}؟ سيتم ربط المعلّق وإعادة حساب الحضور لكل الأيام (الأيام المراجَعة يدوياً لا تتغير، ولا يُحذف أي سجل).`)) return;
    try { const r = await reprocessRange({ id: deviceId, from_date: fromDate, to_date: toDate }).unwrap(); toast.success(r?.detail || 'تمت الجدولة'); }
    catch (e) { toast.error(apiError(e)); }
  };

  if (isLoading) return <LoadingSpinner />;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><ListChecks />مطابقة سجلات الأجهزة</h1>
        <div className="flex gap-2">
          <select className="input w-56" value={deviceId ?? ''} onChange={(e) => setDeviceId(Number(e.target.value))}>
            {(summaries || []).map((d) => <option key={d.device_id} value={d.device_id}>{d.device_name}</option>)}
          </select>
          <button className="btn-outline" onClick={() => refetch()}><RefreshCw size={16} className={isFetching ? 'animate-spin' : ''} />تحديث</button>
        </div>
      </div>

      {!summaries?.length ? <div className="card text-center text-slate-400 py-10">لا توجد أجهزة مسجلة</div> : (
        <>
          <div className="card flex flex-wrap items-end gap-3">
            <div className="flex items-center gap-2 font-bold text-brand-900"><CalendarRange size={18} />الفترة</div>
            <label className="text-xs text-slate-600">من<input type="date" className="input text-sm" value={fromDate} onChange={(e) => setFromDate(e.target.value)} /></label>
            <label className="text-xs text-slate-600">إلى<input type="date" className="input text-sm" value={toDate} onChange={(e) => setToDate(e.target.value)} /></label>
            {(fromDate || toDate) && <button className="btn-outline text-xs" onClick={() => { setFromDate(''); setToDate(''); }}>مسح الفلتر</button>}
            {fromDate && toDate && !rangeOk && <span className="text-xs text-red-600">تاريخ «إلى» قبل «من»</span>}
            <div className="flex gap-2 ms-auto">
              <button className="btn-outline text-xs" disabled={!rangeOk || pulling} onClick={doRangePull}><Download size={14} />سحب هذه الفترة من الجهاز</button>
              <button className="btn-primary text-xs" disabled={!rangeOk || rangeProcessing} onClick={doRangeReprocess}>
                <RotateCcw size={14} className={rangeProcessing ? 'animate-spin' : ''} />إعادة المعالجة بالكامل
              </button>
            </div>
          </div>

          <div className="card space-y-3">
            <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3">
              <Kpi label="سجلات الجهاز الكلية" value={s.device_total} cls="bg-brand-50 text-brand-900" hint="حسب آخر «قراءة كاملة» — اعمل قراءة كاملة لو فاضي" />
              <Kpi label="المستورد" value={s.imported} cls="bg-slate-100 text-slate-800" />
              <Kpi label="المعالج (مربوط بموظف)" value={s.processed} cls="bg-green-50 text-green-800" />
              <Kpi label="المعلّق (رقم غير مربوط)" value={s.pending} cls="bg-amber-50 text-amber-800" />
              <Kpi label="المكرر (آخر قراءة)" value={s.duplicate} cls="bg-sky-50 text-sky-800" />
              <Kpi label="مدموج (جهازين < مهلة الدمج)" value={s.merged} cls="bg-indigo-50 text-indigo-800" hint="بصمة نفس الموظف على جهاز آخر خلال مهلة الدمج — محفوظة ومستبعدة من الحساب" />
              <Kpi label="الفاشل (بسبب معلوم)" value={s.failed} cls="bg-red-50 text-red-700" />
            </div>
            <div className="flex flex-wrap justify-between items-center gap-2 text-sm text-slate-600">
              <div className="flex flex-wrap gap-4">
                <span className="flex items-center gap-1 text-green-700"><CheckCircle2 size={14} />آخر سحب ناجح: {fmtDateTime(s.last_sync_success)}</span>
                <span>آخر مزامنة: {fmtDateTime(s.last_sync?.at)}</span>
                <span>آخر قراءة كاملة: {fmtDateTime(s.last_full_read?.at)}</span>
                {s.last_sync && s.last_sync.unaccounted !== 0 && <span className="text-red-600 font-bold">سجلات غير محسوبة في آخر مزامنة: {n(s.last_sync.unaccounted)}</span>}
                <span className="flex items-center gap-1"><Clock size={14} />ضبط الساعة: {fmtDateTime(s.last_clock_sync_at)}
                  {s.last_clock_drift_seconds != null && ` (فرق ${Math.round(s.last_clock_drift_seconds)} ث)`}</span>
              </div>
              <div className="flex gap-2">
                <button className="btn-outline text-xs" disabled={pulling} onClick={doFull}><Download size={14} />قراءة كاملة</button>
                <button className="btn-primary text-xs" disabled={processing || !s.pending} onClick={doProcess}>
                  <RefreshCw size={14} className={processing ? 'animate-spin' : ''} />معالجة المعلّق
                </button>
              </div>
            </div>
          </div>

          {(unmatched?.length ?? 0) > 0 && (
            <div className="card">
              <h3 className="font-bold mb-1">أرقام مستخدمين على الجهاز غير مربوطة بموظف ({unmatched!.length})</h3>
              <p className="text-xs text-slate-500 mb-3">اربط الرقم بالموظف الصحيح — يتم تحويل سجلاته من «معلّق» إلى «معالج» وحساب الحضور للأيام المتأثرة، مع تسجيل العملية في سجل التدقيق.</p>
              <div className="overflow-x-auto max-h-96">
                <table className="w-full text-sm">
                  <thead className="bg-slate-50 sticky top-0"><tr>
                    <th className="p-2 text-start">رقم الجهاز</th><th className="p-2 text-start">السجلات</th><th className="p-2 text-start">أول / آخر بصمة</th>
                    <th className="p-2 text-start">الموظف</th><th className="p-2" />
                  </tr></thead>
                  <tbody>{unmatched!.map((u) => <MatchRow key={u.device_user_id} deviceId={deviceId!} row={u} />)}</tbody>
                </table>
              </div>
            </div>
          )}

          <div className="card">
            <div className="flex flex-wrap gap-2 mb-3">
              {STATUS.map((st) => (
                <button key={st.key || 'all'} onClick={() => setStatus(st.key)}
                  className={`badge cursor-pointer ${st.cls} ${status === st.key ? 'ring-2 ring-brand-500' : ''}`}>{st.label}</button>
              ))}
              <span className="text-sm text-slate-500 ms-auto">{n(rec?.count)} سجل</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50"><tr>
                  <th className="p-2 text-start">رقم الجهاز</th><th className="p-2 text-start">رقم السجل</th><th className="p-2 text-start">الوقت</th><th className="p-2 text-start">الموظف</th>
                  <th className="p-2 text-start">الحالة</th><th className="p-2 text-start">ملاحظة</th>
                </tr></thead>
                <tbody>
                  {(rec?.results || []).length === 0 ? (
                    <tr><td colSpan={6} className="p-6 text-center text-slate-400">لا توجد سجلات</td></tr>
                  ) : (rec?.results || []).map((r: Any) => (
                    <tr key={r.id} className="border-t">
                      <td className="p-2 font-mono" dir="ltr">{r.device_user_id ?? '—'}</td>
                      <td className="p-2 font-mono text-xs" dir="ltr">{r.device_record_id || '—'}</td>
                      <td className="p-2" dir="ltr">{r.kind === 'raw' ? fmtDateTime(r.timestamp) : String(r.timestamp ?? '—')}</td>
                      <td className="p-2">{r.employee_name || '—'}</td>
                      <td className="p-2"><span className={`badge ${statusOf(r.match_status).cls}`}>{statusOf(r.match_status).label}</span></td>
                      <td className="p-2 text-xs text-slate-600 max-w-md truncate" title={r.match_note}>{r.match_note || ''}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {pages > 1 && (
              <div className="flex justify-center items-center gap-3 mt-3 text-sm">
                <button className="btn-outline text-xs" disabled={page <= 1} onClick={() => setPage(page - 1)}>السابق</button>
                <span>{page} / {pages}</span>
                <button className="btn-outline text-xs" disabled={page >= pages} onClick={() => setPage(page + 1)}>التالي</button>
              </div>
            )}
          </div>
        </>
      )}
    </div>
  );
}
