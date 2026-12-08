import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Clock, Pencil, Plus, Save, Trash2, X } from 'lucide-react';
import { Dept, Multiplier, ScheduleMe, ShiftType, WEEKDAYS, hm, schedulesApi } from '@/api/schedules';

const EMPTY: Partial<ShiftType> = {
  name: '', shift_category: 'FIXED', start_time: '09:00', end_time: '17:00', grace_minutes: 15,
  off_weekdays: '4', department: null, is_active: true,
};
const KIND_AR: Record<string, string> = { regular: 'إضافي عادي', night: 'سهر', friday: 'جمعة', other: 'أخرى' };

export default function ShiftTypesPage() {
  const [shifts, setShifts] = useState<ShiftType[]>([]);
  const [mults, setMults] = useState<Multiplier[]>([]);
  const [depts, setDepts] = useState<Dept[]>([]);
  const [me, setMe] = useState<ScheduleMe | null>(null);
  const [form, setForm] = useState<Partial<ShiftType> | null>(null);
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const [s, m, d, who] = await Promise.all([schedulesApi.shifts(), schedulesApi.multipliers(), schedulesApi.departments(), schedulesApi.me()]);
      setShifts(s); setMults(m); setDepts(d); setMe(who);
    } catch (e) { toast.error((e as Error).message); } finally { setLoading(false); }
  };
  useEffect(() => { load(); }, []);
  const canEdit = !!me?.can_edit_shifts;

  const save = async () => {
    if (!form?.name?.trim()) { toast.error('اكتب اسم الشيفت'); return; }
    try {
      await schedulesApi.saveShift({ ...form, start_time: form.start_time?.slice(0, 5), end_time: form.end_time?.slice(0, 5) });
      toast.success('تم حفظ الشيفت'); setForm(null); load();
    } catch (e) { toast.error((e as Error).message); }
  };
  const remove = async (s: ShiftType) => {
    if (!confirm(`حذف الشيفت "${s.name}"؟ لو مستخدم في جداول سيتم تعطيله فقط.`)) return;
    try { await schedulesApi.deleteShift(s.id); toast.success('تم'); load(); } catch (e) { toast.error((e as Error).message); }
  };
  const toggleDay = (d: number) => {
    const set = new Set((form?.off_weekdays || '').split(',').filter(Boolean).map(Number));
    set.has(d) ? set.delete(d) : set.add(d);
    setForm({ ...form, off_weekdays: [...set].sort().join(',') });
  };
  const saveMult = async (m: Multiplier) => {
    try { await schedulesApi.saveMultiplier(m); toast.success('تم حفظ المعامل'); load(); } catch (e) { toast.error((e as Error).message); }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <h1 className="text-2xl font-bold text-primary flex items-center gap-2"><Clock /> أنواع الشيفتات</h1>
        {canEdit && <button className="btn-primary flex items-center gap-2" onClick={() => setForm({ ...EMPTY })}><Plus size={16} /> شيفت جديد</button>}
      </div>

      {form && (
        <div className="card space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="font-bold text-primary">{form.id ? 'تعديل شيفت' : 'شيفت جديد'}</h2>
            <button onClick={() => setForm(null)} aria-label="close"><X size={18} /></button>
          </div>
          <div className="grid md:grid-cols-3 gap-4">
            <div><label className="label">اسم الشيفت</label><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></div>
            <div><label className="label">النوع</label>
              <select className="input" value={form.shift_category} onChange={(e) => setForm({ ...form, shift_category: e.target.value as ShiftType['shift_category'] })}>
                <option value="FIXED">ثابت</option><option value="VARIABLE">متغير (جدول شهري)</option>
              </select></div>
            <div><label className="label">القسم (اختياري)</label>
              <select className="input" value={form.department ?? ''} onChange={(e) => setForm({ ...form, department: e.target.value ? Number(e.target.value) : null })}>
                <option value="">كل الأقسام</option>{depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select></div>
            <div><label className="label">البداية</label><input type="time" className="input" value={form.start_time?.slice(0, 5)} onChange={(e) => setForm({ ...form, start_time: e.target.value })} /></div>
            <div><label className="label">النهاية (لو أصغر من البداية = يعبر منتصف الليل)</label><input type="time" className="input" value={form.end_time?.slice(0, 5)} onChange={(e) => setForm({ ...form, end_time: e.target.value })} /></div>
            <div><label className="label">دقائق السماح</label><input type="number" min={0} max={120} className="input" value={form.grace_minutes} onChange={(e) => setForm({ ...form, grace_minutes: Number(e.target.value) })} /></div>
          </div>
          <div>
            <label className="label">أيام الراحة الأسبوعية (للشيفت الثابت)</label>
            <div className="flex flex-wrap gap-2">
              {WEEKDAYS.map((w, i) => {
                const on = (form.off_weekdays || '').split(',').includes(String(i));
                return <button type="button" key={i} onClick={() => toggleDay(i)} className={on ? 'btn-primary !py-1' : 'btn-outline !py-1'}>{w}</button>;
              })}
            </div>
          </div>
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={!!form.is_active} onChange={(e) => setForm({ ...form, is_active: e.target.checked })} /> نشط</label>
          <button className="btn-primary flex items-center gap-2" onClick={save}><Save size={16} /> حفظ</button>
        </div>
      )}

      <div className="card overflow-x-auto">
        {loading ? <p className="text-gray-500">جاري التحميل...</p> : shifts.length === 0 ? <p className="text-gray-500">لا توجد شيفتات بعد</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-gray-500 border-b">
              <th className="p-2 text-start">الاسم</th><th className="p-2">النوع</th><th className="p-2">من</th><th className="p-2">إلى</th>
              <th className="p-2">المدة</th><th className="p-2">السماح</th><th className="p-2">الراحة</th><th className="p-2">القسم</th><th className="p-2">الحالة</th>{canEdit && <th />}
            </tr></thead>
            <tbody>{shifts.map((s) => (
              <tr key={s.id} className="border-b last:border-0 text-center">
                <td className="p-2 text-start font-semibold">{s.name}</td>
                <td className="p-2"><span className="badge">{s.shift_category === 'FIXED' ? 'ثابت' : 'متغير'}</span></td>
                <td className="p-2" dir="ltr">{s.start_time.slice(0, 5)}</td>
                <td className="p-2" dir="ltr">{s.end_time.slice(0, 5)}{s.is_overnight && ' 🌙'}</td>
                <td className="p-2" dir="ltr">{hm(s.duration_minutes)}</td>
                <td className="p-2">{s.grace_minutes} د</td>
                <td className="p-2">{(s.off_weekdays || '').split(',').filter(Boolean).map((d) => WEEKDAYS[Number(d)]).join('، ') || '—'}</td>
                <td className="p-2">{s.department_name || 'الكل'}</td>
                <td className="p-2">{s.is_active ? 'نشط' : 'معطّل'}</td>
                {canEdit && <td className="p-2 whitespace-nowrap">
                  <button className="text-primary-light me-2" onClick={() => setForm({ ...s })} aria-label="edit"><Pencil size={16} /></button>
                  <button className="text-red-600" onClick={() => remove(s)} aria-label="delete"><Trash2 size={16} /></button>
                </td>}
              </tr>))}
            </tbody>
          </table>
        )}
      </div>

      <div className="card">
        <h2 className="font-bold text-primary mb-1">معاملات الإضافي</h2>
        <p className="text-xs text-gray-500 mb-3">تُستخدم لحساب "الإضافي المرجّح" بالدقائق (بدون مبالغ). السهر = الإضافي الواقع بين 10 مساءً و6 صباحاً.</p>
        <div className="grid md:grid-cols-3 gap-3">
          {mults.map((m) => (
            <MultiplierRow key={m.id} m={m} canEdit={canEdit} onSave={saveMult} />
          ))}
        </div>
      </div>
    </div>
  );
}

function MultiplierRow({ m, canEdit, onSave }: { m: Multiplier; canEdit: boolean; onSave: (m: Multiplier) => void }) {
  const [v, setV] = useState(m);
  return (
    <div className="border rounded-xl p-3 space-y-2">
      <div className="flex justify-between text-sm"><b>{m.name}</b><span className="badge">{KIND_AR[m.kind]}</span></div>
      <div className="flex gap-2 items-center">
        <span>×</span>
        <input className="input" type="number" step="0.25" min="0.25" disabled={!canEdit} value={v.multiplier} onChange={(e) => setV({ ...v, multiplier: e.target.value })} />
        <label className="flex items-center gap-1 text-xs"><input type="checkbox" disabled={!canEdit} checked={v.is_active} onChange={(e) => setV({ ...v, is_active: e.target.checked })} />نشط</label>
        {canEdit && <button className="btn-outline !px-2" onClick={() => onSave(v)} aria-label="save"><Save size={14} /></button>}
      </div>
    </div>
  );
}
