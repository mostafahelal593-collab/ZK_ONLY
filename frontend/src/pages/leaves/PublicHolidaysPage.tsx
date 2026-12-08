import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { CalendarHeart, Plus, Save, Trash2, Settings2 } from 'lucide-react';
import { leavesApi, rows, WEEKDAYS, type Holiday, type LeaveType, type PolicySettings, type WeeklyOffRule } from '@/api/leaves';
import { schedulesApi, type Dept } from '@/api/schedules';
import EmployeePicker from './EmployeePicker';

const HTYPES = [{ v: 'official', l: 'رسمية' }, { v: 'religious', l: 'دينية' }, { v: 'company', l: 'خاصة بالشركة' }];
const err = (e: unknown) => toast.error((e as Error).message);

export default function PublicHolidaysPage() {
  const [year, setYear] = useState(new Date().getFullYear());
  const [list, setList] = useState<Holiday[]>([]);
  const [f, setF] = useState<Partial<Holiday>>({ name: '', date: '', holiday_type: 'official', is_recurring: false });
  const load = useCallback(() => { leavesApi.holidays(year).then((d) => setList(rows(d))).catch(err); }, [year]);
  useEffect(load, [load]);
  const save = async () => {
    if (!f.name?.trim() || !f.date) { toast.error('اكتب الاسم والتاريخ'); return; }
    try { await leavesApi.saveHoliday(f); toast.success('تم الحفظ'); setF({ name: '', date: '', holiday_type: 'official', is_recurring: false }); load(); } catch (e) { err(e); }
  };
  const del = async (h: Holiday) => {
    if (!confirm(`حذف «${h.name}»؟ الأيام المجمدة سابقاً لن تتغير.`)) return;
    try { await leavesApi.deleteHoliday(h.id); toast.success('تم الحذف'); load(); } catch (e) { err(e); }
  };
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><CalendarHeart />العطلات الرسمية والإعدادات</h1>
      <div className="card space-y-3">
        <div className="flex flex-wrap gap-2 items-end">
          <label className="text-xs w-24">السنة<input type="number" className="input" value={year} onChange={(e) => setYear(Number(e.target.value) || year)} /></label>
          <label className="text-xs flex-1 min-w-[180px]">اسم العطلة<input className="input" value={f.name || ''} onChange={(e) => setF({ ...f, name: e.target.value })} /></label>
          <label className="text-xs">التاريخ<input type="date" className="input" value={f.date || ''} onChange={(e) => setF({ ...f, date: e.target.value })} /></label>
          <label className="text-xs">النوع
            <select className="input" value={f.holiday_type} onChange={(e) => setF({ ...f, holiday_type: e.target.value as Holiday['holiday_type'] })}>
              {HTYPES.map((t) => <option key={t.v} value={t.v}>{t.l}</option>)}
            </select>
          </label>
          <label className="text-xs flex items-center gap-1 pb-2"><input type="checkbox" checked={!!f.is_recurring} onChange={(e) => setF({ ...f, is_recurring: e.target.checked })} />تتكرر كل سنة</label>
          <button className="btn-primary" onClick={save}>{f.id ? <Save size={16} /> : <Plus size={16} />}{f.id ? 'حفظ التعديل' : 'إضافة'}</button>
          {f.id && <button className="btn-outline" onClick={() => setF({ name: '', date: '', holiday_type: 'official', is_recurring: false })}>إلغاء</button>}
        </div>
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr><th className="p-2 text-start">التاريخ</th><th className="p-2 text-start">العطلة</th><th className="p-2 text-start">النوع</th><th className="p-2 text-start">متكررة</th><th /></tr></thead>
          <tbody>
            {list.length === 0 ? <tr><td colSpan={5} className="p-6 text-center text-slate-400">لا توجد عطلات</td></tr> : list.map((h) => (
              <tr key={h.id} className="border-t">
                <td className="p-2" dir="ltr">{h.date}</td><td className="p-2 font-semibold">{h.name}</td>
                <td className="p-2">{h.holiday_type_display}</td><td className="p-2">{h.is_recurring ? 'نعم' : '—'}</td>
                <td className="p-2 whitespace-nowrap">
                  <button className="text-primary-light text-xs me-3" onClick={() => setF(h)}>تعديل</button>
                  <button className="text-red-600" onClick={() => del(h)} aria-label="حذف"><Trash2 size={16} /></button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="grid xl:grid-cols-2 gap-4">
        <WeeklyOffCard />
        <LeaveTypesCard />
      </div>
      <SettingsCard />
    </div>
  );
}

function WeeklyOffCard() {
  const [list, setList] = useState<WeeklyOffRule[]>([]);
  const [depts, setDepts] = useState<Dept[]>([]);
  const [scope, setScope] = useState<'all' | 'dept' | 'emp'>('all');
  const [dept, setDept] = useState('');
  const [emp, setEmp] = useState<{ id: number; name: string } | null>(null);
  const [wd, setWd] = useState('5');
  const load = useCallback(() => { leavesApi.weeklyOffs().then((d) => setList(rows(d))).catch(err); }, []);
  useEffect(load, [load]);
  useEffect(() => { schedulesApi.departments().then(setDepts).catch(() => undefined); }, []);
  const add = async () => {
    if (scope === 'dept' && !dept) { toast.error('اختر القسم'); return; }
    if (scope === 'emp' && !emp) { toast.error('اختر الموظف'); return; }
    try {
      await leavesApi.saveWeeklyOff({ weekday: Number(wd), department: scope === 'dept' ? Number(dept) : null, employee: scope === 'emp' ? emp!.id : null });
      toast.success('تمت الإضافة'); load();
    } catch (e) { err(e); }
  };
  const del = async (id: number) => { try { await leavesApi.deleteWeeklyOff(id); load(); } catch (e) { err(e); } };
  return (
    <div className="card space-y-3">
      <h3 className="font-bold">الإجازة الأسبوعية</h3>
      <p className="text-xs text-slate-500">الأولوية: قواعد الموظف ← قواعد قسمه ← القواعد العامة. التغيير لا يمس الأيام المجمدة سابقاً.</p>
      <div className="flex flex-wrap gap-2 items-end">
        <select className="input w-32" value={scope} onChange={(e) => setScope(e.target.value as 'all' | 'dept' | 'emp')}>
          <option value="all">الكل</option><option value="dept">قسم</option><option value="emp">موظف</option>
        </select>
        {scope === 'dept' && <select className="input w-44" value={dept} onChange={(e) => setDept(e.target.value)}>
          <option value="">— القسم —</option>{depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}</select>}
        {scope === 'emp' && <div className="w-56"><EmployeePicker value={emp} onChange={setEmp} /></div>}
        <select className="input w-32" value={wd} onChange={(e) => setWd(e.target.value)}>{WEEKDAYS.map((w, i) => <option key={i} value={i}>{w}</option>)}</select>
        <button className="btn-primary" onClick={add}><Plus size={16} />إضافة</button>
      </div>
      <ul className="divide-y text-sm">
        {list.map((w) => (
          <li key={w.id} className="flex justify-between py-1.5">
            <span><b>{w.weekday_display}</b> — {w.employee_name ? `الموظف: ${w.employee_name}` : w.department_name ? `القسم: ${w.department_name}` : 'كل الموظفين'}</span>
            <button className="text-red-600" onClick={() => del(w.id)} aria-label="حذف"><Trash2 size={14} /></button>
          </li>
        ))}
        {list.length === 0 && <li className="text-slate-400 py-2">لا توجد قواعد — لا توجد أيام راحة أسبوعية محسوبة</li>}
      </ul>
    </div>
  );
}

function LeaveTypesCard() {
  const [list, setList] = useState<LeaveType[]>([]);
  const empty: Partial<LeaveType> = { name: '', max_days_per_year: null, is_paid: true, requires_approval: true, deduct_from_balance: true, is_active: true };
  const [f, setF] = useState<Partial<LeaveType>>(empty);
  const load = useCallback(() => { leavesApi.leaveTypes().then((d) => setList(rows(d))).catch(err); }, []);
  useEffect(load, [load]);
  const save = async () => {
    if (!f.name?.trim()) { toast.error('اكتب اسم النوع'); return; }
    try { await leavesApi.saveLeaveType(f); toast.success('تم الحفظ'); setF(empty); load(); } catch (e) { err(e); }
  };
  const chk = (k: keyof LeaveType, l: string) => (
    <label className="text-xs flex items-center gap-1"><input type="checkbox" checked={!!f[k]} onChange={(e) => setF({ ...f, [k]: e.target.checked })} />{l}</label>
  );
  return (
    <div className="card space-y-3">
      <h3 className="font-bold">أنواع الإجازات</h3>
      <div className="flex flex-wrap gap-2 items-end">
        <input className="input w-40" placeholder="الاسم" value={f.name || ''} onChange={(e) => setF({ ...f, name: e.target.value })} />
        <input type="number" min="0" className="input w-32" placeholder="أقصى/سنة (فارغ=مفتوح)" value={f.max_days_per_year ?? ''}
          onChange={(e) => setF({ ...f, max_days_per_year: e.target.value === '' ? null : Number(e.target.value) })} />
        {chk('is_paid', 'مدفوعة')}{chk('requires_approval', 'تحتاج موافقة')}{chk('deduct_from_balance', 'تُخصم من الرصيد')}{chk('is_active', 'نشط')}
        <button className="btn-primary" onClick={save}>{f.id ? 'حفظ' : 'إضافة'}</button>
      </div>
      <ul className="divide-y text-sm">
        {list.map((t) => (
          <li key={t.id} className="flex justify-between py-1.5">
            <span className={t.is_active ? '' : 'text-slate-400 line-through'}><b>{t.name}</b> — {t.max_days_per_year ?? 'غير محدود'} يوم
              {!t.is_paid && ' — بدون راتب'}{!t.requires_approval && ' — بدون موافقة'}</span>
            <button className="text-primary-light text-xs" onClick={() => setF(t)}>تعديل</button>
          </li>
        ))}
      </ul>
    </div>
  );
}

function SettingsCard() {
  const [s, setS] = useState<PolicySettings | null>(null);
  useEffect(() => { leavesApi.settings().then(setS).catch(err); }, []);
  if (!s) return null;
  const save = async () => { try { setS(await leavesApi.saveSettings(s)); toast.success('تم حفظ الإعدادات (مسجلة في سجل التدقيق)'); } catch (e) { err(e); } };
  return (
    <div className="card space-y-3">
      <h3 className="font-bold flex items-center gap-2"><Settings2 size={18} />إعدادات سياسة الحضور والتجميد اليومي</h3>
      <div className="grid md:grid-cols-5 gap-3 items-end">
        <label className="text-xs">مهلة دمج البصمة بين جهازين (ثانية)
          <input type="number" min="0" className="input" value={s.multi_device_merge_seconds} onChange={(e) => setS({ ...s, multi_device_merge_seconds: Number(e.target.value) })} /></label>
        <label className="text-xs">وقت التجميد اليومي (ساعة)
          <input type="number" min="0" max="23" className="input" value={s.snapshot_hour} onChange={(e) => setS({ ...s, snapshot_hour: Number(e.target.value) })} /></label>
        <label className="text-xs">(دقيقة)
          <input type="number" min="0" max="59" className="input" value={s.snapshot_minute} onChange={(e) => setS({ ...s, snapshot_minute: Number(e.target.value) })} /></label>
        <label className="text-xs">معامل العمل يوم العطلة/الراحة
          <select className="input" value={s.rest_day_overtime_kind} onChange={(e) => setS({ ...s, rest_day_overtime_kind: e.target.value })}>
            <option value="friday">معامل الجمعة/العطلات</option><option value="regular">العادي</option><option value="night">الليلي</option><option value="other">آخر</option>
          </select></label>
        <label className="text-xs flex items-center gap-1 pb-2"><input type="checkbox" checked={s.deduct_only_confirmed_shift}
          onChange={(e) => setS({ ...s, deduct_only_confirmed_shift: e.target.checked })} />لا خصم تلقائي إلا على وردية مؤكدة</label>
      </div>
      <button className="btn-primary" onClick={save}><Save size={16} />حفظ الإعدادات</button>
    </div>
  );
}
