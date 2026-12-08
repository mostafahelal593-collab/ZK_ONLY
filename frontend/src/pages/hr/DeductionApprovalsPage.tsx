import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Check, ShieldCheck, X } from 'lucide-react';
import { deductionsApi, money, rows, VTYPES, type DeductionResult } from '@/api/hr';
import { Badge, DeptSelect, Empty, Modal, MonthPicker, Stat, Th, now, toastErr } from '@/components/common/ui';

const pad = (n: number) => String(n).padStart(2, '0');
const range = (y: number, m: number) => ({ from_date: `${y}-${pad(m)}-01`, to_date: `${y}-${pad(m)}-${pad(new Date(y, m, 0).getDate())}` });

export default function DeductionApprovalsPage() {
  const n = now();
  const [ym, setYm] = useState({ y: n.y, m: n.m });
  const [dept, setDept] = useState<number | ''>('');
  const [vt, setVt] = useState('');
  const [status, setStatus] = useState('pending_approval');
  const [list, setList] = useState<DeductionResult[]>([]);
  const [sum, setSum] = useState<Record<string, { count: number; total: string }>>({});
  const [act, setAct] = useState<{ r: DeductionResult; ok: boolean } | null>(null);
  const [note, setNote] = useState('');
  const load = useCallback(() => {
    const p = { ...range(ym.y, ym.m), department: dept, violation_type: vt };
    deductionsApi.results({ ...p, status }).then((d) => setList(rows(d))).catch(toastErr);
    deductionsApi.summary(p).then(setSum).catch(() => undefined);
  }, [ym, dept, vt, status]);
  useEffect(load, [load]);
  const decide = async () => {
    if (!act) return;
    if (!act.ok && !note.trim()) { toast.error('اكتب سبب الرفض'); return; }
    try {
      await (act.ok ? deductionsApi.approve(act.r.id, note) : deductionsApi.reject(act.r.id, note));
      toast.success(act.ok ? 'تم اعتماد الخصم — سيدخل مرتب الشهر' : 'تم رفض الخصم');
      setAct(null); setNote(''); load();
    } catch (e) { toastErr(e); }
  };
  const s = (k: string) => sum[k] || { count: 0, total: '0' };
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><ShieldCheck />اعتماد الخصومات</h1>
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="معلق للاعتماد" value={`${s('pending_approval').count} — ${money(s('pending_approval').total)}`} tone="amber" />
        <Stat label="موقوف (اعتراض)" value={s('pending_review').count} tone="accent" />
        <Stat label="معتمد هذا الشهر" value={`${s('approved').count} — ${money(s('approved').total)}`} tone="green" />
        <Stat label="مرفوض" value={s('rejected').count} tone="red" />
      </div>
      <div className="card flex flex-wrap gap-2 items-end">
        <MonthPicker year={ym.y} month={ym.m} onChange={(y, m) => setYm({ y, m })} />
        <DeptSelect value={dept} onChange={setDept} />
        <select className="input w-36" value={vt} onChange={(e) => setVt(e.target.value)}><option value="">كل المخالفات</option>{VTYPES.map((v) => <option key={v.v} value={v.v}>{v.l}</option>)}</select>
        <select className="input w-40" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="pending_approval">بانتظار الاعتماد</option><option value="pending_review">موقوف لاعتراض</option>
          <option value="approved">معتمد</option><option value="rejected">مرفوض</option><option value="">الكل</option></select>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr><Th>الموظف</Th><Th>التاريخ</Th><Th>المخالفة</Th><Th>الدقائق</Th><Th>الحساب خطوة بخطوة</Th><Th>القيمة</Th><Th>الحالة</Th><Th /></tr></thead>
          <tbody>
            {list.length === 0 ? <Empty cols={8} /> : list.map((r) => (
              <tr key={r.id} className="border-t align-top">
                <td className="p-2 font-semibold">{r.employee_name}<div className="text-xs text-slate-500">{r.employee_code} — {r.department_name}</div></td>
                <td className="p-2" dir="ltr">{r.date}</td>
                <td className="p-2">{r.violation_type_display}</td>
                <td className="p-2">{r.raw_minutes}</td>
                <td className="p-2 text-xs max-w-md"><ol className="list-decimal ps-4 space-y-0.5">{(r.steps || []).map((x, i) => <li key={i}>{x}</li>)}</ol></td>
                <td className="p-2 font-bold whitespace-nowrap">{money(r.deduction_amount)}</td>
                <td className="p-2"><Badge status={r.status} label={r.status_display} />{r.review_note && <div className="text-xs text-slate-500 mt-1">{r.review_note}</div>}</td>
                <td className="p-2 whitespace-nowrap">
                  {r.status === 'pending_approval' && <>
                    <button className="btn bg-green-600 text-white hover:bg-green-700 px-2 py-1 me-1" onClick={() => setAct({ r, ok: true })}><Check size={14} />اعتمد</button>
                    <button className="btn-danger px-2 py-1" onClick={() => setAct({ r, ok: false })}><X size={14} />ارفض</button>
                  </>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Modal open={!!act} title={act?.ok ? 'اعتماد الخصم' : 'رفض الخصم'} onClose={() => setAct(null)}>
        {act && <p className="text-sm">{act.r.employee_name} — {act.r.violation_type_display} {act.r.date}: <b>{money(act.r.deduction_amount)}</b></p>}
        <textarea className="input" rows={3} placeholder={act?.ok ? 'ملاحظة (اختياري)' : 'سبب الرفض (مطلوب)'} value={note} onChange={(e) => setNote(e.target.value)} />
        <button className={act?.ok ? 'btn bg-green-600 text-white w-full justify-center' : 'btn-danger w-full justify-center'} onClick={decide}>تأكيد</button>
      </Modal>
    </div>
  );
}
