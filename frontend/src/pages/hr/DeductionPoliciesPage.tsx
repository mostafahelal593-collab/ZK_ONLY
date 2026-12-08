import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import clsx from 'clsx';
import { Copy, Eye, Pencil, Plus, Scale, Share2, Trash2 } from 'lucide-react';
import { deductionsApi, METHODS, VTYPES, type Method, type Policy, type PreviewResult, type Tier, type VType } from '@/api/hr';
import { leavesApi, rows, type ShiftOption } from '@/api/leaves';
import { Badge, DeptSelect, Empty, Modal, Th, toastErr, useBranches, useDepts } from '@/components/common/ui';
import EmployeePicker from '../leaves/EmployeePicker';

type Level = 'global' | 'branch' | 'department' | 'shift' | 'employee';
const LEVELS: { v: Level; l: string }[] = [{ v: 'employee', l: 'موظف' }, { v: 'shift', l: 'وردية' }, { v: 'department', l: 'قسم' }, { v: 'branch', l: 'فرع' }, { v: 'global', l: 'عام' }];
const LEVEL_L: Record<string, string> = Object.fromEntries(LEVELS.map((x) => [x.v, x.l]));
const empty = (): Policy => ({
  name: '', branch: null, department: null, shift: null, employee: null, applies_to: ['late'], grace_minutes: 15,
  grace_behavior: 'from_grace_end', rounding_unit: 'minute', multiplier: '1', deduction_method: 'per_minute',
  per_minute_value: '', per_hour_value: '', percentage_value: '', fixed_amount_value: '', tiers: [],
  max_daily_deduction: '', max_monthly_deduction: '', requires_hr_approval: true, is_active: true,
});
const levelOf = (p: Policy): Level => (p.employee ? 'employee' : p.shift ? 'shift' : p.department ? 'department' : p.branch ? 'branch' : 'global');
const VALUE_FIELD: Record<Exclude<Method, 'tiered'>, keyof Policy> = { per_minute: 'per_minute_value', per_hour: 'per_hour_value', percentage: 'percentage_value', fixed_amount: 'fixed_amount_value' };

/** يحوّل الحقول الفارغة إلى null قبل الإرسال للخادم. */
function clean(p: Policy) {
  const o: Record<string, unknown> = { ...p };
  ['per_minute_value', 'per_hour_value', 'percentage_value', 'fixed_amount_value', 'max_daily_deduction', 'max_monthly_deduction']
    .forEach((k) => { if (o[k] === '' || o[k] === undefined) o[k] = null; });
  ['level', 'branch_name', 'department_name', 'shift_name', 'employee_name', 'deduction_method_display'].forEach((k) => delete o[k]);
  return o;
}

export default function DeductionPoliciesPage() {
  const [list, setList] = useState<Policy[]>([]);
  const [edit, setEdit] = useState<Policy | null>(null);
  const [preview, setPreview] = useState<Policy | null>(null);
  const [apply, setApply] = useState<Policy | null>(null);
  const load = useCallback(() => { deductionsApi.policies().then(setList).catch(toastErr); }, []);
  useEffect(load, [load]);
  const copy = async (p: Policy) => { try { await deductionsApi.copy(p.id!); toast.success('تم نسخ السياسة'); load(); } catch (e) { toastErr(e); } };
  const del = async (p: Policy) => {
    if (!confirm(`حذف سياسة «${p.name}»؟ النتائج المحسوبة سابقاً تحتفظ بنسخة السياسة.`)) return;
    try { await deductionsApi.remove(p.id!); load(); } catch (e) { toastErr(e); }
  };
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between flex-wrap gap-2">
        <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><Scale />سياسات الخصم</h1>
        <button className="btn-primary" onClick={() => setEdit(empty())}><Plus size={16} />إضافة سياسة</button>
      </div>
      <div className="card text-xs text-slate-600">الأولوية: موظف ← وردية ← قسم ← فرع ← عام. المعامل يُطبّق على <b>الدقائق</b> وليس على المبلغ. أي خصم ينتظر اعتماد الموارد البشرية قبل دخوله المرتب.</div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr><Th>الاسم</Th><Th>مستوى التطبيق</Th><Th>المخالفات</Th><Th>طريقة الخصم</Th><Th>السماح</Th><Th>المعامل</Th><Th>الحالة</Th><Th /></tr></thead>
          <tbody>
            {list.length === 0 ? <Empty cols={8} text="لا توجد سياسات بعد" /> : list.map((p) => (
              <tr key={p.id} className="border-t">
                <td className="p-2 font-semibold">{p.name}</td>
                <td className="p-2">{LEVEL_L[p.level || levelOf(p)]}<div className="text-xs text-slate-500">{p.employee_name || p.shift_name || p.department_name || p.branch_name || ''}</div></td>
                <td className="p-2 text-xs">{p.applies_to.map((v) => VTYPES.find((x) => x.v === v)?.l).join('، ')}</td>
                <td className="p-2">{p.deduction_method_display}</td>
                <td className="p-2">{p.grace_minutes} د</td>
                <td className="p-2">×{Number(p.multiplier)}</td>
                <td className="p-2"><Badge status={p.is_active ? 'approved' : 'cancelled'} label={p.is_active ? 'نشطة' : 'موقوفة'} /></td>
                <td className="p-2 whitespace-nowrap space-x-1 rtl:space-x-reverse">
                  <button title="تعديل" className="text-primary-light" onClick={() => setEdit({ ...p, tiers: p.tiers || [] })}><Pencil size={16} /></button>
                  <button title="معاينة" className="text-accent" onClick={() => setPreview(p)}><Eye size={16} /></button>
                  <button title="نسخ" className="text-slate-600" onClick={() => copy(p)}><Copy size={16} /></button>
                  <button title="تطبيق على قسم/فرع" className="text-green-700" onClick={() => setApply(p)}><Share2 size={16} /></button>
                  <button title="حذف" className="text-red-600" onClick={() => del(p)}><Trash2 size={16} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {edit && <PolicyDialog policy={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); load(); }} onPreview={setPreview} />}
      {preview && <PreviewDialog policy={preview} onClose={() => setPreview(null)} />}
      {apply && <ApplyDialog policy={apply} onClose={() => setApply(null)} onDone={() => { setApply(null); load(); }} />}
    </div>
  );
}

function PolicyDialog({ policy, onClose, onSaved, onPreview }: { policy: Policy; onClose: () => void; onSaved: () => void; onPreview: (p: Policy) => void }) {
  const [f, setF] = useState<Policy>(policy);
  const [level, setLevel] = useState<Level>(levelOf(policy));
  const [emp, setEmp] = useState<{ id: number; name: string } | null>(policy.employee ? { id: policy.employee, name: policy.employee_name || '' } : null);
  const [shifts, setShifts] = useState<ShiftOption[]>([]);
  const branches = useBranches();
  const [customMult, setCustomMult] = useState(!['1', '1.5', '2'].includes(String(Number(policy.multiplier))));
  useEffect(() => { leavesApi.shifts().then((d) => setShifts(rows(d))).catch(() => undefined); }, []);
  const set = <K extends keyof Policy>(k: K, v: Policy[K]) => setF((o) => ({ ...o, [k]: v }));
  const toggleV = (v: VType) => set('applies_to', f.applies_to.includes(v) ? f.applies_to.filter((x) => x !== v) : [...f.applies_to, v]);
  const tiers = f.tiers || [];
  const setTier = (i: number, t: Partial<Tier>) => set('tiers', tiers.map((x, j) => (j === i ? { ...x, ...t } : x)));
  const build = (): Policy => ({
    ...f, employee: level === 'employee' ? emp?.id ?? null : null, shift: level === 'shift' ? f.shift : null,
    department: level === 'department' ? f.department : null, branch: level === 'branch' ? f.branch : null, requires_hr_approval: true,
  });
  const submit = async () => {
    if (!f.name.trim()) { toast.error('اكتب اسم السياسة'); return; }
    if (!f.applies_to.length) { toast.error('اختر نوع مخالفة واحد على الأقل'); return; }
    const p = build();
    if (level !== 'global' && !p.employee && !p.shift && !p.department && !p.branch) { toast.error(`اختر ${LEVEL_L[level]}`); return; }
    try { await deductionsApi.save(clean(p) as Partial<Policy>); toast.success('تم حفظ السياسة (مسجلة في سجل التدقيق)'); onSaved(); } catch (e) { toastErr(e); }
  };
  return (
    <Modal open title={f.id ? 'تعديل سياسة خصم' : 'إضافة سياسة خصم'} onClose={onClose} wide>
      <div className="grid md:grid-cols-3 gap-3">
        <label className="text-xs md:col-span-2">الاسم<input className="input" value={f.name} onChange={(e) => set('name', e.target.value)} /></label>
        <label className="text-xs">مستوى التطبيق
          <select className="input" value={level} onChange={(e) => setLevel(e.target.value as Level)}>{LEVELS.map((x) => <option key={x.v} value={x.v}>{x.l}</option>)}</select></label>
        {level === 'employee' && <div className="text-xs md:col-span-3">الموظف<EmployeePicker value={emp} onChange={setEmp} /></div>}
        {level === 'shift' && <label className="text-xs md:col-span-3">الوردية<select className="input" value={f.shift ?? ''} onChange={(e) => set('shift', e.target.value ? Number(e.target.value) : null)}>
          <option value="">— اختر —</option>{shifts.map((s) => <option key={s.id} value={s.id}>{s.name_ar}</option>)}</select></label>}
        {level === 'department' && <div className="text-xs md:col-span-3">القسم<DeptSelect value={f.department ?? ''} onChange={(v) => set('department', v || null)} all="— اختر —" /></div>}
        {level === 'branch' && <label className="text-xs md:col-span-3">الفرع<select className="input" value={f.branch ?? ''} onChange={(e) => set('branch', e.target.value ? Number(e.target.value) : null)}>
          <option value="">— اختر —</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}</select></label>}
      </div>
      <div className="text-xs">نوع المخالفة
        <div className="flex flex-wrap gap-2 mt-1">{VTYPES.map((v) => (
          <button type="button" key={v.v} onClick={() => toggleV(v.v)} className={clsx('px-3 py-1.5 rounded-full border text-xs', f.applies_to.includes(v.v) ? 'bg-primary-light text-white border-primary-light' : 'bg-white')}>{v.l}</button>
        ))}</div>
      </div>
      <div className="grid md:grid-cols-4 gap-3">
        <label className="text-xs">فترة السماح (دقيقة)<input type="number" min="0" className="input" value={f.grace_minutes} onChange={(e) => set('grace_minutes', Number(e.target.value))} /></label>
        <label className="text-xs">عند تجاوز السماح
          <select className="input" value={f.grace_behavior} onChange={(e) => set('grace_behavior', e.target.value as Policy['grace_behavior'])}>
            <option value="from_grace_end">يُحسب من نهاية السماح</option><option value="from_shift_start">يُحسب من بداية الوردية</option></select></label>
        <label className="text-xs">وحدة الاحتساب
          <select className="input" value={f.rounding_unit} onChange={(e) => set('rounding_unit', e.target.value as Policy['rounding_unit'])}>
            <option value="minute">بالدقيقة</option><option value="quarter">بربع الساعة</option></select></label>
        <label className="text-xs">معامل الضرب على الدقائق
          <div className="flex gap-1">
            <select className="input" value={customMult ? 'c' : String(Number(f.multiplier))} onChange={(e) => { if (e.target.value === 'c') setCustomMult(true); else { setCustomMult(false); set('multiplier', e.target.value); } }}>
              <option value="1">1</option><option value="1.5">1.5</option><option value="2">2</option><option value="c">مخصص</option></select>
            {customMult && <input type="number" step="0.05" min="0.05" className="input w-20" value={f.multiplier} onChange={(e) => set('multiplier', e.target.value)} />}
          </div></label>
      </div>
      <div>
        <div className="text-xs mb-1">طريقة الخصم</div>
        <div className="flex flex-wrap border-b">{METHODS.map((m) => (
          <button type="button" key={m.v} onClick={() => set('deduction_method', m.v)}
            className={clsx('px-4 py-2 text-sm -mb-px border-b-2', f.deduction_method === m.v ? 'border-primary-light text-primary-light font-bold' : 'border-transparent text-slate-500')}>{m.l}</button>
        ))}</div>
        <div className="pt-3">
          {f.deduction_method !== 'tiered' ? (
            <label className="text-xs block max-w-xs">{{ per_minute: 'قيمة الدقيقة', per_hour: 'قيمة الساعة', percentage: 'النسبة % من الراتب', fixed_amount: 'المبلغ الثابت' }[f.deduction_method]}
              <input type="number" min="0" step="0.01" className="input" value={(f[VALUE_FIELD[f.deduction_method]] as string) ?? ''} onChange={(e) => set(VALUE_FIELD[f.deduction_method as Exclude<Method, 'tiered'>], e.target.value as never)} /></label>
          ) : (
            <div className="space-y-2">
              {tiers.map((t, i) => (
                <div key={i} className="flex flex-wrap gap-2 items-end bg-slate-50 rounded-lg p-2">
                  <span className="text-xs pb-2">من {i === 0 ? 0 : (tiers[i - 1].up_to_minutes ?? 0) + 1} إلى</span>
                  <input type="number" min="1" className="input w-24" placeholder="بدون حد" value={t.up_to_minutes ?? ''} onChange={(e) => setTier(i, { up_to_minutes: e.target.value ? Number(e.target.value) : null })} />
                  <span className="text-xs pb-2">دقيقة ←</span>
                  <select className="input w-36" value={t.method} onChange={(e) => setTier(i, { method: e.target.value as Tier['method'] })}>
                    {METHODS.filter((m) => m.v !== 'tiered').map((m) => <option key={m.v} value={m.v}>{m.l}</option>)}</select>
                  <input type="number" min="0" step="0.01" className="input w-28" placeholder="القيمة" value={t.value} onChange={(e) => setTier(i, { value: e.target.value })} />
                  <button type="button" className="text-red-600 pb-2" onClick={() => set('tiers', tiers.filter((_, j) => j !== i))}><Trash2 size={16} /></button>
                </div>
              ))}
              <button type="button" className="btn-outline" onClick={() => set('tiers', [...tiers, { up_to_minutes: null, method: 'per_minute', value: '' }])}><Plus size={14} />أضف شريحة</button>
              <p className="text-xs text-slate-500">اترك «إلى» فارغاً في آخر شريحة لتكون مفتوحة.</p>
            </div>
          )}
        </div>
      </div>
      <div className="grid md:grid-cols-3 gap-3">
        <label className="text-xs">سقف الخصم اليومي (اختياري)<input type="number" min="0" className="input" value={f.max_daily_deduction ?? ''} onChange={(e) => set('max_daily_deduction', e.target.value)} /></label>
        <label className="text-xs">سقف الخصم الشهري (اختياري)<input type="number" min="0" className="input" value={f.max_monthly_deduction ?? ''} onChange={(e) => set('max_monthly_deduction', e.target.value)} /></label>
        <div className="text-xs space-y-2 pt-4">
          <label className="flex items-center gap-1"><input type="checkbox" checked disabled />يحتاج اعتماد HR (إلزامي)</label>
          <label className="flex items-center gap-1"><input type="checkbox" checked={f.is_active} onChange={(e) => set('is_active', e.target.checked)} />السياسة نشطة</label>
        </div>
      </div>
      <div className="flex gap-2 justify-end pt-2 border-t">
        <button className="btn-outline" onClick={() => onPreview(build())}><Eye size={16} />معاينة</button>
        <button className="btn-outline" onClick={onClose}>إلغاء</button>
        <button className="btn-primary" onClick={submit}>حفظ</button>
      </div>
    </Modal>
  );
}

function PreviewDialog({ policy, onClose }: { policy: Policy; onClose: () => void }) {
  const [minutes, setMinutes] = useState(30);
  const [vtype, setVtype] = useState<VType>(policy.applies_to[0] || 'late');
  const [salary, setSalary] = useState('6000');
  const [res, setRes] = useState<PreviewResult | null>(null);
  const run = async () => {
    try {
      // نرسل حقول السياسة كما هي في النموذج (حتى التعديلات غير المحفوظة)
      const body = clean(policy);
      delete body.id;
      body.name = body.name || 'معاينة';
      setRes(await deductionsApi.preview({ ...body, minutes, violation_type: vtype, salary }));
    } catch (e) { toastErr(e); }
  };
  return (
    <Modal open title={`معاينة: ${policy.name || 'سياسة جديدة'}`} onClose={onClose}>
      <div className="grid grid-cols-3 gap-2">
        <label className="text-xs">الدقائق<input type="number" min="0" className="input" value={minutes} onChange={(e) => setMinutes(Number(e.target.value))} /></label>
        <label className="text-xs">المخالفة<select className="input" value={vtype} onChange={(e) => setVtype(e.target.value as VType)}>{VTYPES.map((v) => <option key={v.v} value={v.v}>{v.l}</option>)}</select></label>
        <label className="text-xs">الراتب (للنسبة)<input type="number" className="input" value={salary} onChange={(e) => setSalary(e.target.value)} /></label>
      </div>
      <button className="btn-primary w-full justify-center" onClick={run}>احسب</button>
      {res && (
        <div className="space-y-2">
          <ol className="list-decimal ps-5 text-sm space-y-1 bg-slate-50 rounded-lg p-3">{res.steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
          <div className="rounded-lg bg-primary text-white p-3 text-center font-bold">{res.sentence}</div>
        </div>
      )}
    </Modal>
  );
}

function ApplyDialog({ policy, onClose, onDone }: { policy: Policy; onClose: () => void; onDone: () => void }) {
  const depts = useDepts();
  const branches = useBranches();
  const [d, setD] = useState<number[]>([]);
  const [b, setB] = useState<number[]>([]);
  const tog = (arr: number[], set: (x: number[]) => void, id: number) => set(arr.includes(id) ? arr.filter((x) => x !== id) : [...arr, id]);
  const go = async () => {
    try { const r = await deductionsApi.applyTo(policy.id!, d, b); toast.success(`تم إنشاء ${r.length} سياسة`); onDone(); } catch (e) { toastErr(e); }
  };
  return (
    <Modal open title={`نسخ «${policy.name}» وتطبيقها`} onClose={onClose}>
      <div className="grid grid-cols-2 gap-4 text-sm">
        <div><div className="font-bold mb-1">الأقسام</div>{depts.map((x) => <label key={x.id} className="flex gap-1 items-center"><input type="checkbox" checked={d.includes(x.id)} onChange={() => tog(d, setD, x.id)} />{x.name}</label>)}</div>
        <div><div className="font-bold mb-1">الفروع</div>{branches.map((x) => <label key={x.id} className="flex gap-1 items-center"><input type="checkbox" checked={b.includes(x.id)} onChange={() => tog(b, setB, x.id)} />{x.name_ar}</label>)}</div>
      </div>
      <button className="btn-primary w-full justify-center" onClick={go} disabled={!d.length && !b.length}>تطبيق</button>
    </Modal>
  );
}
