import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import { Calculator, CheckCheck, FileDown, FileSpreadsheet, Lock, Wallet } from 'lucide-react';
import { money, payrollApi, type MonthSummary, type PayrollRow } from '@/api/hr';
import { downloadFile } from '@/api/schedules';
import { Badge, DeptSelect, Empty, MonthPicker, Stat, Th, now, toastErr } from '@/components/common/ui';

export default function PayrollPage() {
  const n = now();
  const [ym, setYm] = useState({ y: n.y, m: n.m });
  const [dept, setDept] = useState<number | ''>('');
  const [sum, setSum] = useState<MonthSummary | null>(null);
  const [list, setList] = useState<PayrollRow[]>([]);
  const [busy, setBusy] = useState(false);
  const load = useCallback(() => {
    payrollApi.month(ym.y, ym.m, dept).then((d) => { setSum(d.summary); setList(d.results); }).catch(toastErr);
  }, [ym, dept]);
  useEffect(load, [load]);
  const run = async (fn: () => Promise<unknown>, ok: (r: never) => string, ask?: string) => {
    if (ask && !confirm(ask)) return;
    setBusy(true);
    try { const r = await fn(); toast.success(ok(r as never)); load(); } catch (e) { toastErr(e); } finally { setBusy(false); }
  };
  const calc = () => run(() => payrollApi.calculate({ year: ym.y, month: ym.m, department_id: dept || null }),
    (r: { calculated: number; skipped_locked: unknown[]; skipped_no_salary?: unknown[] }) =>
      `تم حساب ${r.calculated} — مقفول: ${r.skipped_locked.length}${r.skipped_no_salary ? ` — بلا هيكل راتب: ${r.skipped_no_salary.length}` : ''}`);
  const tag = `${ym.y}_${String(ym.m).padStart(2, '0')}`;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><Wallet />مسير المرتبات</h1>
      <div className="card flex flex-wrap gap-2 items-end">
        <DeptSelect value={dept} onChange={setDept} />
        <MonthPicker year={ym.y} month={ym.m} onChange={(y, m) => setYm({ y, m })} />
        <div className="flex-1" />
        <button className="btn-primary" disabled={busy || sum?.month_locked} onClick={calc}><Calculator size={16} />احسب الكل</button>
        <button className="btn bg-green-600 text-white hover:bg-green-700" disabled={busy || sum?.month_locked}
          onClick={() => run(() => payrollApi.approveAll(ym.y, ym.m), (r: { done: number }) => `تم اعتماد ${r.done}`, 'اعتماد كل المرتبات المحسوبة؟ (الاعتماد ≠ الصرف)')}><CheckCheck size={16} />اعتمد المحسوبين</button>
        <button className="btn bg-primary text-white" disabled={busy || sum?.month_locked}
          onClick={() => run(() => payrollApi.lockAll(ym.y, ym.m), (r: { done: number }) => `تم قفل ${r.done}`, 'قفل الشهر؟ لن يمكن التعديل إلا بإعادة فتح بصلاحية خاصة.')}><Lock size={16} />أقفل الشهر</button>
        <button className="btn-outline" onClick={() => downloadFile(`/payroll/${ym.y}/${ym.m}/export/`, `payroll_${tag}.xlsx`).catch(toastErr)}><FileSpreadsheet size={16} />Excel</button>
        <button className="btn-outline" onClick={() => downloadFile(`/pdf/payroll/${ym.y}/${ym.m}/${dept ? `?department_id=${dept}` : ''}`, `payroll_${tag}.pdf`).catch(toastErr)}><FileDown size={16} />PDF</button>
      </div>
      {sum?.month_locked && <div className="card bg-slate-800 text-white flex items-center gap-2"><Lock size={18} />هذا الشهر مقفول بالكامل — أي تعديل يتطلب إعادة فتح المرتب بصلاحية خاصة ويُسجّل في سجل التدقيق.</div>}
      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="إجمالي المستحقات" value={money(sum?.gross)} tone="accent" />
        <Stat label="إجمالي الخصومات" value={money(sum?.deductions)} tone="red" />
        <Stat label="صافي المرتبات" value={money(sum?.net)} tone="green" />
        <Stat label="عدد الموظفين" value={sum?.count ?? 0} />
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr><Th>الموظف</Th><Th>الأساسي</Th><Th>البدلات</Th><Th>ساعات الإضافي</Th><Th>قيمة الإضافي</Th><Th>الخصومات</Th><Th>الصافي</Th><Th>الحالة</Th><Th /></tr></thead>
          <tbody>
            {list.length === 0 ? <Empty cols={9} text="لا توجد مرتبات محسوبة لهذا الشهر — اضغط «احسب الكل»" /> : list.map((p) => (
              <tr key={p.id} className="border-t">
                <td className="p-2 font-semibold">{p.employee_name}<div className="text-xs text-slate-500">{p.employee_code} — {p.department_name}</div></td>
                <td className="p-2">{money(p.basic_salary)}</td><td className="p-2">{money(p.total_allowances)}</td>
                <td className="p-2">{Number(p.overtime_hours)}</td><td className="p-2">{money(p.overtime_value)}</td>
                <td className="p-2 text-red-700">{money(p.total_deductions)}</td><td className="p-2 font-bold text-green-700">{money(p.net_salary)}</td>
                <td className="p-2"><Badge status={p.status} label={p.status_display} /></td>
                <td className="p-2 whitespace-nowrap text-xs"><Link className="text-primary-light me-3" to={`/payroll/${p.id}`}>التفاصيل</Link>
                  <Link className="text-accent" to={`/payslip/${p.employee}/${p.year}/${p.month}`}>الكشف</Link></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
