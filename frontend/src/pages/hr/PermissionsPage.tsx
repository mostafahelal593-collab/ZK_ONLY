import { useCallback, useEffect, useMemo, useState } from 'react';
import toast from 'react-hot-toast';
import clsx from 'clsx';
import { Check, Clock3, Plus, X } from 'lucide-react';
import { permitsApi, PTYPES, rows, type PermBalance, type PermReq, type PType } from '@/api/hr';
import { leavesApi, type LeaveMe } from '@/api/leaves';
import { Badge, Empty, Modal, Stat, Th, now, toastErr } from '@/components/common/ui';
import EmployeePicker from '../leaves/EmployeePicker';

const toMin = (t: string) => { const [h, m] = t.split(':').map(Number); return h * 60 + m; };
const hm = (m: number) => `${Math.floor(m / 60)}س ${m % 60}د`;

export default function PermissionsPage() {
  const n = now();
  const [me, setMe] = useState<LeaveMe | null>(null);
  const [tab, setTab] = useState<'mine' | 'approve'>('mine');
  const [bal, setBal] = useState<PermBalance | null>(null);
  const [mine, setMine] = useState<PermReq[]>([]);
  const [pending, setPending] = useState<PermReq[]>([]);
  const [open, setOpen] = useState(false);
  const [act, setAct] = useState<{ r: PermReq; ok: boolean } | null>(null);
  const [note, setNote] = useState('');
  useEffect(() => { leavesApi.me().then(setMe).catch(toastErr); }, []);
  const load = useCallback(() => {
    if (!me) return;
    if (me.employee_id) {
      permitsApi.balance({ year: n.y, month: n.m }).then(setBal).catch(() => setBal(null));
      permitsApi.requests({ mine: true }).then((d) => setMine(rows(d))).catch(toastErr);
    }
    if (me.can_approve || me.is_admin) permitsApi.requests({ status: 'pending' }).then((d) => setPending(rows(d))).catch(toastErr);
  }, [me, n.y, n.m]);
  useEffect(load, [load]);
  const monthKey = `${n.y}-${String(n.m).padStart(2, '0')}`;
  const pendingMine = mine.filter((r) => r.status === 'pending').length;
  const approvedMonth = mine.filter((r) => r.status === 'approved' && r.date.startsWith(monthKey)).length;
  const decide = async () => {
    if (!act) return;
    if (!act.ok && !note.trim()) { toast.error('اكتب سبب الرفض'); return; }
    try { await (act.ok ? permitsApi.approve(act.r.id, note) : permitsApi.reject(act.r.id, note)); toast.success('تم'); setAct(null); setNote(''); load(); } catch (e) { toastErr(e); }
  };
  const cancel = async (r: PermReq) => { if (!confirm('إلغاء الطلب؟')) return; try { await permitsApi.cancel(r.id); load(); } catch (e) { toastErr(e); } };
  const canApprove = !!(me?.can_approve || me?.is_admin);
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><Clock3 />الأذون</h1>
        <button className="btn-primary" onClick={() => setOpen(true)}><Plus size={16} />طلب إذن جديد</button>
      </div>
      {me?.employee_id && (
        <div className="grid sm:grid-cols-3 gap-3">
          <Stat label="رصيد الأذون المتبقي هذا الشهر" value={bal ? `${Number(bal.remaining_hours)} ساعة` : '—'} tone="accent" />
          <Stat label="أذون معلقة" value={pendingMine} tone="amber" />
          <Stat label="أذون معتمدة هذا الشهر" value={approvedMonth} tone="green" />
        </div>
      )}
      {canApprove && (
        <div className="flex border-b">
          {([['mine', 'طلباتي'], ['approve', `انتظار موافقتي (${pending.length})`]] as const).map(([k, l]) => (
            <button key={k} onClick={() => setTab(k)} className={clsx('px-4 py-2 text-sm -mb-px border-b-2', tab === k ? 'border-primary-light text-primary-light font-bold' : 'border-transparent text-slate-500')}>{l}</button>
          ))}
        </div>
      )}
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr>{tab === 'approve' && <Th>الموظف</Th>}<Th>النوع</Th><Th>التاريخ</Th><Th>من</Th><Th>إلى</Th><Th>المدة</Th><Th>السبب</Th><Th>الحالة</Th><Th /></tr></thead>
          <tbody>
            {(tab === 'mine' ? mine : pending).length === 0 ? <Empty cols={9} /> : (tab === 'mine' ? mine : pending).map((r) => (
              <tr key={r.id} className="border-t">
                {tab === 'approve' && <td className="p-2 font-semibold">{r.employee_name}</td>}
                <td className="p-2">{r.permission_type_display}</td><td className="p-2" dir="ltr">{r.date}</td>
                <td className="p-2" dir="ltr">{r.start_time?.slice(0, 5) || '—'}</td><td className="p-2" dir="ltr">{r.end_time?.slice(0, 5) || '—'}</td>
                <td className="p-2">{hm(r.duration_minutes)}</td><td className="p-2 text-xs max-w-xs">{r.reason}</td>
                <td className="p-2"><Badge status={r.status} label={r.status_display} />{r.rejection_reason && <div className="text-xs text-red-600">{r.rejection_reason}</div>}
                  {r.status === 'pending' && r.current_level > 1 && <div className="text-xs text-slate-500">المستوى {r.current_level}</div>}</td>
                <td className="p-2 whitespace-nowrap">
                  {tab === 'approve' ? <>
                    <button className="btn bg-green-600 text-white px-2 py-1 me-1" onClick={() => setAct({ r, ok: true })}><Check size={14} />موافقة</button>
                    <button className="btn-danger px-2 py-1" onClick={() => setAct({ r, ok: false })}><X size={14} />رفض</button>
                  </> : r.status === 'pending' && <button className="text-red-600 text-xs" onClick={() => cancel(r)}>إلغاء</button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {open && <RequestDialog me={me} balance={bal} onClose={() => setOpen(false)} onDone={() => { setOpen(false); load(); }} />}
      <Modal open={!!act} title={act?.ok ? 'موافقة على الإذن' : 'رفض الإذن'} onClose={() => setAct(null)}>
        <textarea className="input" rows={3} placeholder={act?.ok ? 'ملاحظة (اختياري)' : 'سبب الرفض (مطلوب)'} value={note} onChange={(e) => setNote(e.target.value)} />
        <button className="btn-primary w-full justify-center" onClick={decide}>تأكيد</button>
      </Modal>
    </div>
  );
}

function RequestDialog({ me, balance, onClose, onDone }: { me: LeaveMe | null; balance: PermBalance | null; onClose: () => void; onDone: () => void }) {
  const [type, setType] = useState<PType>('late_in');
  const [date, setDate] = useState(new Date().toISOString().slice(0, 10));
  const [start, setStart] = useState('09:00');
  const [end, setEnd] = useState('10:00');
  const [reason, setReason] = useState('');
  const [emp, setEmp] = useState<{ id: number; name: string } | null>(null);
  const [bal, setBal] = useState<PermBalance | null>(balance);
  const forOther = !!(me?.can_approve || me?.is_admin);
  useEffect(() => {
    const [y, m] = date.split('-').map(Number);
    if (!y) return;
    permitsApi.balance({ employee_id: emp?.id ?? '', year: y, month: m }).then(setBal).catch(() => setBal(null));
  }, [date, emp]);
  const minutes = useMemo(() => (start && end ? toMin(end) - toMin(start) : 0), [start, end]);
  const remainingMin = bal ? Math.round(Number(bal.remaining_hours) * 60) : null;
  const over = remainingMin !== null && minutes > remainingMin;
  const submit = async () => {
    const employee = emp?.id ?? me?.employee_id;
    if (!employee) { toast.error('حسابك غير مربوط بموظف — اختر موظفاً'); return; }
    if (minutes <= 0) { toast.error('وقت النهاية يجب أن يكون بعد البداية'); return; }
    if (over) { toast.error('المدة أكبر من الرصيد المتبقي'); return; }
    if (!reason.trim()) { toast.error('اكتب السبب'); return; }
    try {
      await permitsApi.create({ employee, permission_type: type, date, start_time: start, end_time: end, duration_minutes: minutes, reason });
      toast.success('تم إرسال الطلب للموافقة'); onDone();
    } catch (e) { toastErr(e); }
  };
  return (
    <Modal open title="طلب إذن جديد" onClose={onClose}>
      {forOther && <div className="text-xs">الموظف (اتركه فارغاً لنفسك)<EmployeePicker value={emp} onChange={setEmp} /></div>}
      <label className="text-xs block">النوع<select className="input" value={type} onChange={(e) => setType(e.target.value as PType)}>{PTYPES.map((p) => <option key={p.v} value={p.v}>{p.l}</option>)}</select></label>
      <div className="grid grid-cols-3 gap-2">
        <label className="text-xs">التاريخ<input type="date" className="input" value={date} onChange={(e) => setDate(e.target.value)} /></label>
        <label className="text-xs">من<input type="time" className="input" value={start} onChange={(e) => setStart(e.target.value)} /></label>
        <label className="text-xs">إلى<input type="time" className="input" value={end} onChange={(e) => setEnd(e.target.value)} /></label>
      </div>
      <div className={clsx('rounded-lg p-2 text-sm', over || minutes <= 0 ? 'bg-red-50 text-red-700' : 'bg-blue-50 text-primary')}>
        المدة: <b>{minutes > 0 ? hm(minutes) : '—'}</b>{remainingMin !== null && <> — الرصيد المتبقي: <b>{hm(Math.max(remainingMin, 0))}</b></>}
        {over && <div>المدة تتجاوز الرصيد المتبقي</div>}
      </div>
      <label className="text-xs block">السبب<textarea className="input" rows={2} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
      <button className="btn-primary w-full justify-center" onClick={submit} disabled={over || minutes <= 0}>إرسال</button>
    </Modal>
  );
}
