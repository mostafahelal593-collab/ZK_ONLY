import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Check, FileText, Send, X, Ban } from 'lucide-react';
import { leavesApi, rows, type Balance, type LeaveMe, type LeaveReq, type LeaveType } from '@/api/leaves';
import EmployeePicker from './EmployeePicker';

const ST: Record<LeaveReq['status'], string> = {
  pending: 'bg-amber-100 text-amber-800', approved: 'bg-green-100 text-green-700',
  rejected: 'bg-red-100 text-red-700', cancelled: 'bg-slate-100 text-slate-600',
};
const FILTERS = [{ k: 'pending', l: 'معلقة' }, { k: 'approved', l: 'معتمدة' }, { k: 'rejected', l: 'مرفوضة' }, { k: 'cancelled', l: 'ملغاة' }, { k: '', l: 'الكل' }];

export default function LeaveRequestsPage() {
  const [me, setMe] = useState<LeaveMe | null>(null);
  const [types, setTypes] = useState<LeaveType[]>([]);
  const [list, setList] = useState<LeaveReq[]>([]);
  const [status, setStatus] = useState('pending');
  const [mine, setMine] = useState(false);
  const [emp, setEmp] = useState<{ id: number; name: string } | null>(null);
  const [bal, setBal] = useState<Balance[]>([]);
  const [f, setF] = useState({ leave_type: '', start_date: '', end_date: '', reason: '' });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    leavesApi.me().then((m) => {
      setMe(m);
      if (m.employee_id) setEmp({ id: m.employee_id, name: m.employee_name || '' });
      if (!m.can_approve) setMine(true);
    }).catch(() => undefined);
    leavesApi.leaveTypes().then((d) => setTypes(rows(d).filter((t) => t.is_active))).catch(() => undefined);
  }, []);
  const load = useCallback(() => {
    leavesApi.requests({ status, mine: mine || undefined }).then((d) => setList(rows(d))).catch((e) => toast.error((e as Error).message));
  }, [status, mine]);
  useEffect(load, [load]);
  useEffect(() => {
    if (!emp) { setBal([]); return; }
    leavesApi.employeeBalance(emp.id, new Date().getFullYear()).then((d) => setBal(d.balances)).catch(() => setBal([]));
  }, [emp, list]);

  const submit = async () => {
    if (!emp || !f.leave_type || !f.start_date) { toast.error('اختر الموظف ونوع الإجازة والتاريخ'); return; }
    setBusy(true);
    try {
      const r = await leavesApi.createRequest({ employee: emp.id, leave_type: Number(f.leave_type), start_date: f.start_date,
        end_date: f.end_date || f.start_date, reason: f.reason });
      toast.success(`تم تقديم الطلب (${r.total_days} يوم) — ${r.status_display}`);
      setF({ leave_type: '', start_date: '', end_date: '', reason: '' }); load();
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  const act = async (fn: () => Promise<unknown>, ok: string) => {
    try { await fn(); toast.success(ok); load(); } catch (e) { toast.error((e as Error).message); }
  };
  const reject = (r: LeaveReq) => {
    const reason = prompt('سبب الرفض:');
    if (reason?.trim()) act(() => leavesApi.reject(r.id, reason), 'تم الرفض');
  };
  const sel = types.find((t) => String(t.id) === f.leave_type);
  const selBal = bal.find((b) => String(b.leave_type) === f.leave_type);

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><FileText />طلبات الإجازة</h1>
      <div className="card space-y-3">
        <h3 className="font-bold">تقديم طلب إجازة</h3>
        <div className="grid md:grid-cols-6 gap-2 items-end">
          <div className="md:col-span-2 text-xs">الموظف
            {me?.can_approve ? <EmployeePicker value={emp} onChange={setEmp} /> : <div className="input bg-slate-50">{emp?.name || 'حسابك غير مربوط بموظف'}</div>}
          </div>
          <label className="text-xs">نوع الإجازة
            <select className="input" value={f.leave_type} onChange={(e) => setF({ ...f, leave_type: e.target.value })}>
              <option value="">—</option>
              {types.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </label>
          <label className="text-xs">من<input type="date" className="input" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></label>
          <label className="text-xs">إلى<input type="date" className="input" value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></label>
          <button className="btn-primary" disabled={busy} onClick={submit}><Send size={16} />تقديم</button>
          <label className="md:col-span-5 text-xs">السبب<input className="input" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></label>
        </div>
        {sel && (
          <p className="text-xs text-slate-600">
            {sel.requires_approval ? 'يحتاج موافقة رئيس القسم' : 'يُعتمد تلقائياً'} — {sel.is_paid ? 'مدفوعة' : 'بدون راتب'}
            {selBal && sel.max_days_per_year != null && sel.deduct_from_balance && ` — المتبقي: ${selBal.remaining} يوم`}
            {' '}(العطلات الرسمية وأيام الراحة لا تُحسب من الإجازة)
          </p>
        )}
      </div>

      <div className="card">
        <div className="flex flex-wrap gap-2 mb-3 items-center">
          {FILTERS.map((x) => (
            <button key={x.k || 'all'} onClick={() => setStatus(x.k)} className={`badge cursor-pointer ${status === x.k ? 'ring-2 ring-brand-500' : ''} bg-slate-100`}>{x.l}</button>
          ))}
          {me?.can_approve && (
            <label className="ms-auto text-sm flex items-center gap-1"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} />طلباتي فقط</label>
          )}
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr>
              <th className="p-2 text-start">الموظف</th><th className="p-2 text-start">القسم</th><th className="p-2 text-start">النوع</th>
              <th className="p-2 text-start">الفترة</th><th className="p-2 text-start">الأيام</th><th className="p-2 text-start">الحالة</th><th className="p-2" />
            </tr></thead>
            <tbody>
              {list.length === 0 ? <tr><td colSpan={7} className="p-6 text-center text-slate-400">لا توجد طلبات</td></tr> : list.map((r) => (
                <tr key={r.id} className="border-t align-top">
                  <td className="p-2">{r.employee_name}{r.reason && <div className="text-xs text-slate-500">{r.reason}</div>}</td>
                  <td className="p-2">{r.department_name || '—'}</td>
                  <td className="p-2">{r.leave_type_name}</td>
                  <td className="p-2" dir="ltr">{r.start_date}{r.end_date !== r.start_date ? ` → ${r.end_date}` : ''}</td>
                  <td className="p-2">{Number(r.total_days)}</td>
                  <td className="p-2"><span className={`badge ${ST[r.status]}`}>{r.status_display}</span>
                    {r.approved_by_name && <div className="text-xs text-slate-500">{r.approved_by_name}</div>}
                    {r.rejection_reason && <div className="text-xs text-red-600">{r.rejection_reason}</div>}
                  </td>
                  <td className="p-2 whitespace-nowrap">
                    {r.status === 'pending' && me?.can_approve && r.employee !== me.employee_id && (<>
                      <button className="btn-primary text-xs me-1" onClick={() => act(() => leavesApi.approve(r.id), 'تم الاعتماد')}><Check size={14} />اعتماد</button>
                      <button className="btn-outline text-xs me-1" onClick={() => reject(r)}><X size={14} />رفض</button>
                    </>)}
                    {(r.status === 'pending' || (r.status === 'approved' && me?.can_approve)) && (
                      <button className="text-xs text-red-600" onClick={() => confirm('إلغاء الطلب؟ (لو معتمد يُرجع الرصيد)') && act(() => leavesApi.cancel(r.id), 'تم الإلغاء')}>
                        <Ban size={14} className="inline" /> إلغاء</button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}
