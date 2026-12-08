import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Wallet } from 'lucide-react';
import { leavesApi, type Balance, type LeaveMe } from '@/api/leaves';
import EmployeePicker from './EmployeePicker';

export default function LeaveBalancesPage() {
  const [me, setMe] = useState<LeaveMe | null>(null);
  const [emp, setEmp] = useState<{ id: number; name: string } | null>(null);
  const [year, setYear] = useState(new Date().getFullYear());
  const [rows, setRows] = useState<Balance[]>([]);
  const [edit, setEdit] = useState<Record<number, string>>({});

  useEffect(() => {
    leavesApi.me().then((m) => { setMe(m); if (m.employee_id) setEmp({ id: m.employee_id, name: m.employee_name || '' }); })
      .catch(() => undefined);
  }, []);
  const load = useCallback(() => {
    if (!emp) { setRows([]); return; }
    leavesApi.employeeBalance(emp.id, year).then((d) => { setRows(d.balances); setEdit({}); })
      .catch((e) => toast.error((e as Error).message));
  }, [emp, year]);
  useEffect(load, [load]);

  const save = async (b: Balance) => {
    try { await leavesApi.saveBalance({ id: b.id, allocated: edit[b.id] }); toast.success('تم تعديل المستحق (مسجل في سجل التدقيق)'); load(); }
    catch (e) { toast.error((e as Error).message); }
  };

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><Wallet />رصيد الإجازات</h1>
      <div className="card flex flex-wrap gap-3 items-end">
        <div className="w-80 text-xs">الموظف
          {me?.can_approve ? <EmployeePicker value={emp} onChange={setEmp} /> : <div className="input bg-slate-50">{emp?.name || 'حسابك غير مربوط بموظف'}</div>}
        </div>
        <label className="text-xs w-28">السنة<input type="number" className="input" value={year} onChange={(e) => setYear(Number(e.target.value) || year)} /></label>
      </div>
      {emp && (
        <div className="grid sm:grid-cols-2 xl:grid-cols-4 gap-3">
          {rows.map((b) => {
            const pct = Number(b.allocated) > 0 ? Math.min(100, ((Number(b.used) + Number(b.pending)) / Number(b.allocated)) * 100) : 0;
            return (
              <div key={b.id} className="card space-y-2">
                <div className="flex justify-between items-center"><h3 className="font-bold">{b.leave_type_name}</h3>
                  <span className="text-2xl font-extrabold text-primary-light">{Number(b.remaining)}</span></div>
                <div className="h-2 rounded bg-slate-100 overflow-hidden"><div className="h-full bg-accent" style={{ width: `${pct}%` }} /></div>
                <div className="grid grid-cols-3 text-xs text-center">
                  <div><div className="text-slate-500">المستحق</div><b>{Number(b.allocated)}</b></div>
                  <div><div className="text-slate-500">المستخدم</div><b>{Number(b.used)}</b></div>
                  <div><div className="text-slate-500">معلّق</div><b>{Number(b.pending)}</b></div>
                </div>
                {me?.is_admin && (
                  <div className="flex gap-2">
                    <input type="number" step="0.5" min="0" className="input text-xs" placeholder="تعديل المستحق" value={edit[b.id] ?? ''}
                      onChange={(e) => setEdit({ ...edit, [b.id]: e.target.value })} />
                    <button className="btn-outline text-xs" disabled={!edit[b.id]} onClick={() => save(b)}>حفظ</button>
                  </div>
                )}
              </div>
            );
          })}
          {rows.length === 0 && <div className="card text-slate-400 text-center col-span-full">لا توجد أنواع إجازات نشطة</div>}
        </div>
      )}
    </div>
  );
}
