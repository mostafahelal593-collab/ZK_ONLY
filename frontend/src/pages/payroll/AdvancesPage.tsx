import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import clsx from 'clsx';
import { Coins, Plus } from 'lucide-react';
import { money, payrollApi, rows, type Advance } from '@/api/hr';
import { MONTHS } from '@/api/schedules';
import { Badge, Empty, Modal, Th, now, toastErr } from '@/components/common/ui';
import EmployeePicker from '../leaves/EmployeePicker';

const TABS = [{ v: 'active', l: 'نشطة' }, { v: 'completed', l: 'مكتملة' }, { v: 'cancelled', l: 'ملغاة' }];
const SCH: Record<string, string> = { paid: 'مدفوع', deducted: 'مخصوم', due: 'مستحق' };

export default function AdvancesPage() {
  const [tab, setTab] = useState('active');
  const [list, setList] = useState<Advance[]>([]);
  const [open, setOpen] = useState(false);
  const [show, setShow] = useState<Advance | null>(null);
  const load = useCallback(() => { payrollApi.advances(tab).then((d) => setList(rows(d))).catch(toastErr); }, [tab]);
  useEffect(load, [load]);
  const cancel = async (a: Advance) => { if (!confirm('إلغاء السلفة؟ الأقساط غير المخصومة لن تُخصم.')) return; try { await payrollApi.cancelAdvance(a.id); toast.success('تم الإلغاء'); load(); } catch (e) { toastErr(e); } };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><Coins />السلف والأقساط</h1>
        <button className="btn-primary" onClick={() => setOpen(true)}><Plus size={16} />سلفة جديدة</button>
      </div>
      <div className="flex border-b">{TABS.map((t) => (
        <button key={t.v} onClick={() => setTab(t.v)} className={clsx('px-4 py-2 text-sm -mb-px border-b-2', tab === t.v ? 'border-primary-light text-primary-light font-bold' : 'border-transparent text-slate-500')}>{t.l}</button>
      ))}</div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr><Th>الموظف</Th><Th>المبلغ</Th><Th>التاريخ</Th><Th>القسط الشهري</Th><Th>المدفوع</Th><Th>المتبقي</Th><Th>أقساط متبقية</Th><Th>يبدأ</Th><Th>الحالة</Th><Th /></tr></thead>
          <tbody>{list.length === 0 ? <Empty cols={10} /> : list.map((a) => (
            <tr key={a.id} className="border-t">
              <td className="p-2 font-semibold">{a.employee_name}<div className="text-xs text-slate-500">{a.department_name}</div></td>
              <td className="p-2">{money(a.amount)}</td><td className="p-2" dir="ltr">{a.date}</td><td className="p-2">{money(a.monthly_installment)}</td>
              <td className="p-2 text-green-700">{money(a.paid_amount)}</td><td className="p-2 text-red-700">{money(a.remaining_amount)}</td>
              <td className="p-2">{a.remaining_installments}</td><td className="p-2">{MONTHS[a.start_month - 1]} {a.start_year}</td>
              <td className="p-2"><Badge status={a.status} label={a.status_display} /></td>
              <td className="p-2 whitespace-nowrap text-xs"><button className="text-primary-light me-3" onClick={() => setShow(a)}>جدول الأقساط</button>
                {a.status === 'active' && <button className="text-red-600" onClick={() => cancel(a)}>إلغاء</button>}</td>
            </tr>))}</tbody>
        </table>
      </div>
      <Modal open={!!show} title={`جدول أقساط ${show?.employee_name || ''}`} onClose={() => setShow(null)}>
        <table className="w-full text-sm"><tbody>{show?.schedule.map((s, i) => (
          <tr key={i} className="border-t"><td className="p-2">{MONTHS[s.month - 1]} {s.year}</td><td className="p-2">{money(s.amount)}</td><td className="p-2"><Badge status={s.status} label={SCH[s.status]} /></td></tr>
        ))}</tbody></table>
      </Modal>
      {open && <NewAdvance onClose={() => setOpen(false)} onDone={() => { setOpen(false); load(); }} />}
    </div>
  );
}

function NewAdvance({ onClose, onDone }: { onClose: () => void; onDone: () => void }) {
  const n = now();
  const nextM = n.m === 12 ? 1 : n.m + 1;
  const [emp, setEmp] = useState<{ id: number; name: string } | null>(null);
  const [f, setF] = useState({ amount: '', date: new Date().toISOString().slice(0, 10), installment_months: 3, start_year: n.m === 12 ? n.y + 1 : n.y, start_month: nextM, reason: '' });
  const inst = Number(f.amount) && f.installment_months ? (Number(f.amount) / f.installment_months) : 0;
  const save = async () => {
    if (!emp) { toast.error('اختر الموظف'); return; }
    try { await payrollApi.createAdvance({ ...f, employee: emp.id }); toast.success('تم تسجيل السلفة'); onDone(); } catch (e) { toastErr(e); }
  };
  return (
    <Modal open title="سلفة جديدة" onClose={onClose}>
      <div className="text-xs">الموظف<EmployeePicker value={emp} onChange={setEmp} /></div>
      <div className="grid grid-cols-2 gap-2">
        <label className="text-xs">المبلغ<input type="number" min="1" className="input" value={f.amount} onChange={(e) => setF({ ...f, amount: e.target.value })} /></label>
        <label className="text-xs">التاريخ<input type="date" className="input" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></label>
        <label className="text-xs">عدد الأقساط (شهور)<input type="number" min="1" className="input" value={f.installment_months} onChange={(e) => setF({ ...f, installment_months: Number(e.target.value) })} /></label>
        <label className="text-xs">يبدأ الخصم
          <div className="flex gap-1"><select className="input" value={f.start_month} onChange={(e) => setF({ ...f, start_month: Number(e.target.value) })}>{MONTHS.map((m, i) => <option key={i} value={i + 1}>{m}</option>)}</select>
            <input type="number" className="input w-20" value={f.start_year} onChange={(e) => setF({ ...f, start_year: Number(e.target.value) })} /></div></label>
      </div>
      <label className="text-xs block">السبب<input className="input" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></label>
      <div className="bg-blue-50 rounded-lg p-2 text-sm text-primary">القسط الشهري التقريبي: <b>{money(inst)}</b> (يحسبه الخادم بدقة)</div>
      <button className="btn-primary w-full justify-center" onClick={save}>حفظ</button>
    </Modal>
  );
}
