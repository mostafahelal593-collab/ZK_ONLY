import { useCallback, useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { CheckCircle2, FileText, Lock, Plus, Trash2, Unlock } from 'lucide-react';
import { ITEM_TYPES, money, payrollApi, type PayItem, type PayrollDetail } from '@/api/hr';
import { MONTHS } from '@/api/schedules';
import { Badge, Modal, toastErr } from '@/components/common/ui';

const OT: Record<string, string> = { regular: 'عادي', night: 'ليلي', friday: 'جمعة/عطلة' };

export default function PayrollDetailPage() {
  const { payrollId } = useParams();
  const id = Number(payrollId);
  const [p, setP] = useState<PayrollDetail | null>(null);
  const [item, setItem] = useState({ item_type: 'bonus', description: '', amount: '' });
  const [reopen, setReopen] = useState(false);
  const [reason, setReason] = useState('');
  const load = useCallback(() => { payrollApi.detail(id).then(setP).catch(toastErr); }, [id]);
  useEffect(load, [load]);
  if (!p) return <div className="card">جارِ التحميل…</div>;
  const earnings = p.items.filter((i) => Number(i.amount) > 0);
  const deductions = p.items.filter((i) => Number(i.amount) < 0);
  const act = async (fn: () => Promise<PayrollDetail>, msg: string, ask?: string) => {
    if (ask && !confirm(ask)) return;
    try { setP(await fn()); toast.success(msg); } catch (e) { toastErr(e); }
  };
  const addItem = async () => {
    if (!item.amount || Number(item.amount) <= 0) { toast.error('اكتب مبلغاً موجباً — الإشارة تُحدد من نوع البند'); return; }
    try { setP(await payrollApi.addItem(id, item)); setItem({ item_type: 'bonus', description: '', amount: '' }); toast.success('تمت إضافة البند'); } catch (e) { toastErr(e); }
  };
  const delItem = async (i: PayItem) => { if (!confirm('حذف البند اليدوي؟')) return; try { await payrollApi.deleteItem(i.id); load(); } catch (e) { toastErr(e); } };
  const doReopen = async () => {
    if (!reason.trim()) { toast.error('سبب إعادة الفتح مطلوب'); return; }
    await act(() => payrollApi.reopen(id, reason), 'تمت إعادة الفتح (مسجلة في سجل التدقيق)');
    setReopen(false); setReason('');
  };
  const editable = !p.is_locked && p.status !== 'locked';
  const Table = ({ title, list, tone }: { title: string; list: PayItem[]; tone: string }) => (
    <div className="card">
      <h3 className={`font-bold mb-2 ${tone}`}>{title}</h3>
      <table className="w-full text-sm"><tbody>
        {list.map((i) => (
          <tr key={i.id} className="border-t">
            <td className="p-2">{i.item_type_display}<div className="text-xs text-slate-500">{i.description}{!i.is_auto && ` — يدوي (${i.created_by_name})`}</div></td>
            <td className="p-2 text-end font-semibold whitespace-nowrap">{money(Math.abs(Number(i.amount)))}</td>
            <td className="p-2 w-6">{!i.is_auto && editable && <button className="text-red-600" onClick={() => delItem(i)}><Trash2 size={14} /></button>}</td>
          </tr>
        ))}
        {list.length === 0 && <tr><td className="p-3 text-slate-400">—</td></tr>}
      </tbody></table>
    </div>
  );
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <Link to="/payroll" className="text-xs text-primary-light">← مسير المرتبات</Link>
          <h1 className="text-2xl font-extrabold text-brand-900">{p.employee_name} <span className="text-base text-slate-500">{MONTHS[p.month - 1]} {p.year}</span></h1>
          <div className="text-xs text-slate-500">{p.employee_code} — {p.department_name} — {p.branch_name}</div>
        </div>
        <div className="flex flex-wrap gap-2 items-center">
          <Badge status={p.status} label={p.status_display} />
          {p.status === 'calculated' && <button className="btn bg-green-600 text-white" onClick={() => act(() => payrollApi.approve(id), 'تم الاعتماد')}><CheckCircle2 size={16} />اعتماد</button>}
          {p.status === 'approved' && !p.is_locked && <button className="btn bg-primary text-white" onClick={() => act(() => payrollApi.lock(id), 'تم القفل', 'قفل المرتب؟')}><Lock size={16} />قفل</button>}
          {(p.is_locked || p.status === 'approved') && <button className="btn-outline" onClick={() => setReopen(true)}><Unlock size={16} />إعادة فتح</button>}
          <Link className="btn-outline" to={`/payslip/${p.employee}/${p.year}/${p.month}`}><FileText size={16} />كشف المرتب</Link>
        </div>
      </div>
      <div className="grid md:grid-cols-2 gap-4">
        <Table title={`المستحقات (${money(p.gross_salary)})`} list={earnings} tone="text-green-700" />
        <Table title={`الخصومات (${money(p.total_deductions)})`} list={deductions} tone="text-red-700" />
      </div>
      <div className="card bg-primary text-white flex flex-wrap justify-between items-center">
        <span className="text-lg">صافي المرتب</span><span className="text-3xl font-extrabold">{money(p.net_salary)}</span>
      </div>
      <div className="card">
        <h3 className="font-bold mb-2">الوقت الإضافي: {Number(p.overtime_hours)} ساعة — {money(p.overtime_value)}</h3>
        <p className="text-xs text-slate-500 mb-2">القيمة = (الدقائق × المعامل) ÷ 60 × قيمة الساعة (الأساسي ÷ أيام الشهر ÷ ساعات اليوم)</p>
        <table className="w-full text-sm"><thead className="bg-slate-50"><tr><th className="p-2 text-start">النوع</th><th className="p-2 text-start">الدقائق</th><th className="p-2 text-start">المعامل</th><th className="p-2 text-start">القيمة</th></tr></thead>
          <tbody>{(p.calculation_details?.overtime || []).map((o) => (
            <tr key={o.kind} className="border-t"><td className="p-2">{OT[o.kind] || o.kind}</td><td className="p-2">{o.minutes}</td><td className="p-2">×{o.multiplier}</td><td className="p-2">{money(o.value)}</td></tr>
          ))}</tbody></table>
      </div>
      {editable && (
        <div className="card flex flex-wrap gap-2 items-end">
          <h3 className="font-bold w-full">إضافة بند يدوي</h3>
          <select className="input w-44" value={item.item_type} onChange={(e) => setItem({ ...item, item_type: e.target.value })}>
            {ITEM_TYPES.map((t) => <option key={t.v} value={t.v}>{t.l} {t.earn ? '(+)' : '(−)'}</option>)}</select>
          <input className="input flex-1 min-w-[160px]" placeholder="الوصف" value={item.description} onChange={(e) => setItem({ ...item, description: e.target.value })} />
          <input type="number" min="0" step="0.01" className="input w-32" placeholder="المبلغ" value={item.amount} onChange={(e) => setItem({ ...item, amount: e.target.value })} />
          <button className="btn-primary" onClick={addItem}><Plus size={16} />إضافة</button>
        </div>
      )}
      <Modal open={reopen} title="إعادة فتح المرتب" onClose={() => setReopen(false)}>
        <p className="text-xs text-slate-600">تتطلب صلاحية خاصة (مدير النظام / مدير الموارد البشرية). يُسجّل المستخدم والوقت والقيم قبل/بعد في سجل التدقيق.</p>
        <textarea className="input" rows={3} placeholder="سبب إعادة الفتح (مطلوب)" value={reason} onChange={(e) => setReason(e.target.value)} />
        <button className="btn-danger w-full justify-center" onClick={doReopen}>تأكيد إعادة الفتح</button>
      </Modal>
    </div>
  );
}
