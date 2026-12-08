import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Banknote, Plus, Save, Trash2 } from 'lucide-react';
import { money, payrollApi, rows, type PayrollSettings, type SalaryStructure } from '@/api/hr';
import { Empty, Modal, Th, toastErr, useBranches } from '@/components/common/ui';
import EmployeePicker from '../leaves/EmployeePicker';

const empty = (): SalaryStructure => ({ employee: 0, basic_salary: '', housing_allowance: 0, transport_allowance: 0, meal_allowance: 0, other_allowances: [], daily_hours: 8, effective_from: new Date().toISOString().slice(0, 10), branch: null });

export default function SalaryStructuresPage() {
  const [list, setList] = useState<SalaryStructure[]>([]);
  const [search, setSearch] = useState('');
  const [edit, setEdit] = useState<SalaryStructure | null>(null);
  const load = useCallback(() => { payrollApi.structures({ search }).then((d) => setList(rows(d))).catch(toastErr); }, [search]);
  useEffect(() => { const t = setTimeout(load, 300); return () => clearTimeout(t); }, [load]);
  const del = async (s: SalaryStructure) => { if (!confirm('حذف هيكل الراتب؟')) return; try { await payrollApi.removeStructure(s.id!); load(); } catch (e) { toastErr(e); } };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-2">
        <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><Banknote />هياكل الرواتب</h1>
        <button className="btn-primary" onClick={() => setEdit(empty())}><Plus size={16} />هيكل راتب جديد</button>
      </div>
      <SettingsCard />
      <div className="card space-y-2">
        <input className="input max-w-xs" placeholder="بحث بالاسم أو الكود…" value={search} onChange={(e) => setSearch(e.target.value)} />
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-slate-50"><tr><Th>الموظف</Th><Th>الأساسي</Th><Th>سكن</Th><Th>انتقال</Th><Th>وجبة</Th><Th>بدلات أخرى</Th><Th>إجمالي البدلات</Th><Th>ساعات اليوم</Th><Th>قيمة الساعة</Th><Th>ساري من</Th><Th /></tr></thead>
            <tbody>{list.length === 0 ? <Empty cols={11} /> : list.map((s) => (
              <tr key={s.id} className="border-t">
                <td className="p-2 font-semibold">{s.employee_name}<div className="text-xs text-slate-500">{s.employee_code} — {s.department_name}</div></td>
                <td className="p-2">{money(s.basic_salary)}</td><td className="p-2">{money(s.housing_allowance)}</td><td className="p-2">{money(s.transport_allowance)}</td>
                <td className="p-2">{money(s.meal_allowance)}</td><td className="p-2 text-xs">{s.other_allowances.map((a) => `${a.name}: ${a.amount}`).join('، ') || '—'}</td>
                <td className="p-2">{money(s.total_allowances)}</td><td className="p-2">{Number(s.daily_hours)}</td><td className="p-2">{money(s.hour_value)}</td>
                <td className="p-2" dir="ltr">{s.effective_from}</td>
                <td className="p-2 whitespace-nowrap"><button className="text-primary-light text-xs me-3" onClick={() => setEdit(s)}>تعديل</button>
                  <button className="text-red-600" onClick={() => del(s)}><Trash2 size={14} /></button></td>
              </tr>))}</tbody>
          </table>
        </div>
      </div>
      {edit && <StructureDialog value={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); load(); }} />}
    </div>
  );
}

function StructureDialog({ value, onClose, onSaved }: { value: SalaryStructure; onClose: () => void; onSaved: () => void }) {
  const [f, setF] = useState<SalaryStructure>(value);
  const [emp, setEmp] = useState<{ id: number; name: string } | null>(value.employee ? { id: value.employee, name: value.employee_name || '' } : null);
  const [monthly, setMonthly] = useState('');
  const branches = useBranches();
  const num = (k: keyof SalaryStructure, l: string) => (
    <label className="text-xs">{l}<input type="number" min="0" step="0.01" className="input" value={f[k] as string} onChange={(e) => setF({ ...f, [k]: e.target.value })} /></label>
  );
  const save = async () => {
    if (!emp) { toast.error('اختر الموظف'); return; }
    if (!f.basic_salary) { toast.error('الراتب الأساسي مطلوب'); return; }
    try {
      await payrollApi.saveStructure({ ...f, employee: emp.id, other_allowances: f.other_allowances.filter((a) => a.name.trim()) });
      if (monthly) await payrollApi.setMonthlySalary(emp.id, monthly);
      toast.success('تم الحفظ'); onSaved();
    } catch (e) { toastErr(e); }
  };
  const oa = f.other_allowances;
  return (
    <Modal open title={f.id ? 'تعديل هيكل الراتب' : 'هيكل راتب جديد'} onClose={onClose} wide>
      <div className="text-xs">الموظف<EmployeePicker value={emp} onChange={setEmp} /></div>
      <div className="grid md:grid-cols-4 gap-3">
        {num('basic_salary', 'الراتب الأساسي')}{num('housing_allowance', 'بدل سكن')}{num('transport_allowance', 'بدل انتقال')}{num('meal_allowance', 'بدل وجبة')}
        {num('daily_hours', 'ساعات اليوم')}
        <label className="text-xs">ساري من<input type="date" className="input" value={f.effective_from} onChange={(e) => setF({ ...f, effective_from: e.target.value })} /></label>
        <label className="text-xs">الفرع<select className="input" value={f.branch ?? ''} onChange={(e) => setF({ ...f, branch: e.target.value ? Number(e.target.value) : null })}>
          <option value="">فرع الموظف</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}</select></label>
        <label className="text-xs">الراتب الشهري الإجمالي (ملف الموظف)<input type="number" min="0" className="input" placeholder="بدون تغيير" value={monthly} onChange={(e) => setMonthly(e.target.value)} /></label>
      </div>
      <div className="space-y-2">
        <div className="text-xs font-bold">بدلات أخرى</div>
        {oa.map((a, i) => (
          <div key={i} className="flex gap-2">
            <input className="input" placeholder="اسم البدل" value={a.name} onChange={(e) => setF({ ...f, other_allowances: oa.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)) })} />
            <input type="number" className="input w-32" placeholder="المبلغ" value={a.amount} onChange={(e) => setF({ ...f, other_allowances: oa.map((x, j) => (j === i ? { ...x, amount: e.target.value } : x)) })} />
            <button className="text-red-600" onClick={() => setF({ ...f, other_allowances: oa.filter((_, j) => j !== i) })}><Trash2 size={14} /></button>
          </div>
        ))}
        <button className="btn-outline" onClick={() => setF({ ...f, other_allowances: [...oa, { name: '', amount: 0 }] })}><Plus size={14} />إضافة بدل</button>
      </div>
      <div className="flex justify-end gap-2 border-t pt-3"><button className="btn-outline" onClick={onClose}>إلغاء</button><button className="btn-primary" onClick={save}><Save size={16} />حفظ</button></div>
    </Modal>
  );
}

function SettingsCard() {
  const [s, setS] = useState<PayrollSettings | null>(null);
  useEffect(() => { payrollApi.settings().then(setS).catch(() => undefined); }, []);
  if (!s) return null;
  const save = async () => { try { setS(await payrollApi.saveSettings(s)); toast.success('تم حفظ إعدادات المرتبات'); } catch (e) { toastErr(e); } };
  return (
    <div className="card flex flex-wrap gap-3 items-end">
      <h3 className="font-bold w-full">إعدادات حساب المرتبات</h3>
      <label className="text-xs w-40">قاسم أيام الشهر<input type="number" min="1" className="input" value={s.month_days_divisor} onChange={(e) => setS({ ...s, month_days_divisor: Number(e.target.value) })} /></label>
      <label className="text-xs w-40">ساعات اليوم الافتراضية<input type="number" min="1" step="0.5" className="input" value={s.default_daily_hours} onChange={(e) => setS({ ...s, default_daily_hours: e.target.value })} /></label>
      <label className="text-xs flex items-center gap-1 pb-2"><input type="checkbox" checked={s.deduct_unpaid_leave} onChange={(e) => setS({ ...s, deduct_unpaid_leave: e.target.checked })} />خصم الإجازة بدون أجر</label>
      <label className="text-xs flex items-center gap-1 pb-2"><input type="checkbox" checked={s.include_overtime} onChange={(e) => setS({ ...s, include_overtime: e.target.checked })} />احتساب الإضافي</label>
      <button className="btn-primary" onClick={save}><Save size={16} />حفظ</button>
    </div>
  );
}
