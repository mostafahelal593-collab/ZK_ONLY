import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { CalendarDays, ChevronLeft, ChevronRight, Lock, Repeat, X } from 'lucide-react';
import { leavesApi, rows, WEEKDAYS, type CalDay, type Calendar, type LeaveMe, type Override, type ShiftOption } from '@/api/leaves';
import EmployeePicker from './EmployeePicker';

const KIND: Record<CalDay['kind'], { label: string; cls: string }> = {
  work: { label: 'يوم عمل', cls: 'bg-white border-slate-200' },
  holiday: { label: 'عطلة رسمية', cls: 'bg-rose-50 border-rose-300' },
  weekly_off: { label: 'راحة أسبوعية', cls: 'bg-slate-100 border-slate-300' },
  leave: { label: 'إجازة معتمدة', cls: 'bg-emerald-50 border-emerald-300' },
  leave_pending: { label: 'إجازة معلقة', cls: 'bg-amber-50 border-amber-300' },
  no_shift: { label: 'بدون وردية', cls: 'bg-white border-dashed border-slate-300' },
};

export default function LeaveCalendarPage() {
  const now = new Date();
  const [ym, setYm] = useState({ y: now.getFullYear(), m: now.getMonth() + 1 });
  const [emp, setEmp] = useState<{ id: number; name: string } | null>(null);
  const [me, setMe] = useState<LeaveMe | null>(null);
  const [cal, setCal] = useState<Calendar | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    leavesApi.me().then((m) => {
      setMe(m);
      if (m.employee_id) setEmp({ id: m.employee_id, name: m.employee_name || '' });
    }).catch(() => undefined);
  }, []);
  const load = useCallback(() => {
    setLoading(true);
    leavesApi.calendar({ year: ym.y, month: ym.m, employee_id: emp?.id ?? '' })
      .then(setCal).catch((e) => toast.error((e as Error).message)).finally(() => setLoading(false));
  }, [ym, emp]);
  useEffect(load, [load]);

  const move = (d: number) => setYm(({ y, m }) => {
    const t = m + d;
    return t < 1 ? { y: y - 1, m: 12 } : t > 12 ? { y: y + 1, m: 1 } : { y, m: t };
  });
  const days = cal?.days || [];
  const lead = days.length ? days[0].weekday : 0; // 0 = الأحد
  const counts = days.reduce<Record<string, number>>((a, d) => ({ ...a, [d.kind]: (a[d.kind] || 0) + 1 }), {});

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap justify-between items-center gap-3">
        <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><CalendarDays />التقويم الشهري</h1>
        <div className="flex items-center gap-2">
          <button className="btn-outline" onClick={() => move(-1)} aria-label="السابق"><ChevronRight size={16} /></button>
          <span className="font-bold w-28 text-center">{ym.m} / {ym.y}</span>
          <button className="btn-outline" onClick={() => move(1)} aria-label="التالي"><ChevronLeft size={16} /></button>
        </div>
      </div>
      <div className="card flex flex-wrap gap-3 items-center">
        <div className="w-80"><EmployeePicker value={emp} onChange={setEmp} placeholder="اختر موظفاً لعرض ورديته وإجازاته" /></div>
        {!emp && <span className="text-sm text-slate-500">بدون موظف: تظهر العطلات الرسمية فقط</span>}
        <div className="flex flex-wrap gap-2 ms-auto text-xs">
          {Object.entries(KIND).map(([k, v]) => (
            <span key={k} className={`px-2 py-1 rounded border ${v.cls}`}>{v.label}{counts[k] ? ` (${counts[k]})` : ''}</span>
          ))}
          <span className="px-2 py-1 rounded border flex items-center gap-1"><Lock size={12} />مجمّد</span>
        </div>
      </div>
      <div className={`card ${loading ? 'opacity-60' : ''}`}>
        <div className="grid grid-cols-7 gap-2 text-center text-xs font-bold text-slate-500 mb-2">
          {WEEKDAYS.map((w) => <div key={w}>{w}</div>)}
        </div>
        <div className="grid grid-cols-7 gap-2">
          {Array.from({ length: lead }).map((_, i) => <div key={`e${i}`} />)}
          {days.map((d) => {
            const k = KIND[d.kind];
            return (
              <div key={d.date} className={`min-h-[86px] rounded-lg border p-1.5 text-xs ${k.cls}`} title={k.label}>
                <div className="flex justify-between items-center">
                  <span className="font-extrabold text-sm">{Number(d.date.slice(8))}</span>
                  {d.frozen && <Lock size={11} className="text-slate-400" />}
                </div>
                {d.holiday && <div className="text-rose-700 font-semibold truncate">{d.holiday}</div>}
                {d.leave && <div className="text-emerald-700 font-semibold truncate">{d.leave}</div>}
                {d.kind === 'weekly_off' && <div className="text-slate-500">راحة</div>}
                {d.shift && d.kind !== 'weekly_off' && (
                  <div className="text-slate-600 truncate">{d.shift}{d.start_time ? <span dir="ltr"> {d.start_time}-{d.end_time}</span> : null}</div>
                )}
                {d.source === 'override' && <div className="text-indigo-600 flex items-center gap-1"><Repeat size={10} />تبديل</div>}
              </div>
            );
          })}
        </div>
      </div>
      {me?.can_approve && emp && <OverridesCard employee={emp} onChange={load} />}
    </div>
  );
}

function OverridesCard({ employee, onChange }: { employee: { id: number; name: string }; onChange: () => void }) {
  const [list, setList] = useState<Override[]>([]);
  const [shifts, setShifts] = useState<ShiftOption[]>([]);
  const [f, setF] = useState({ start_date: '', end_date: '', new_shift: '', reason: '' });
  const [swap, setSwap] = useState<{ id: number; name: string } | null>(null);
  const load = useCallback(() => { leavesApi.overrides(employee.id).then((d) => setList(rows(d))).catch(() => undefined); }, [employee.id]);
  useEffect(load, [load]);
  useEffect(() => { leavesApi.shifts().then((d) => setShifts(rows(d))).catch(() => undefined); }, []);
  const submit = async () => {
    if (!f.start_date || !f.new_shift || !f.reason.trim()) { toast.error('حدد التاريخ والوردية والسبب'); return; }
    try {
      await leavesApi.createOverride({ employee: employee.id, start_date: f.start_date, end_date: f.end_date || f.start_date,
        new_shift: Number(f.new_shift), reason: f.reason, swapped_with: swap?.id ?? null });
      toast.success('تم تبديل الوردية'); setF({ start_date: '', end_date: '', new_shift: '', reason: '' }); setSwap(null); load(); onChange();
    } catch (e) { toast.error((e as Error).message); }
  };
  const cancel = async (id: number) => {
    if (!confirm('إلغاء التبديل؟ (يتم تعطيله ولا يُحذف، ويُعاد تجميد الأيام المتأثرة)')) return;
    try { await leavesApi.cancelOverride(id); toast.success('تم الإلغاء'); load(); onChange(); } catch (e) { toast.error((e as Error).message); }
  };
  return (
    <div className="card space-y-3">
      <h3 className="font-bold flex items-center gap-2"><Repeat size={18} />تبديل وردية مؤقت — {employee.name}</h3>
      <div className="grid md:grid-cols-6 gap-2 items-end">
        <label className="text-xs">من<input type="date" className="input" value={f.start_date} onChange={(e) => setF({ ...f, start_date: e.target.value })} /></label>
        <label className="text-xs">إلى (اختياري)<input type="date" className="input" value={f.end_date} onChange={(e) => setF({ ...f, end_date: e.target.value })} /></label>
        <label className="text-xs">الوردية الجديدة
          <select className="input" value={f.new_shift} onChange={(e) => setF({ ...f, new_shift: e.target.value })}>
            <option value="">—</option>
            {shifts.map((s) => <option key={s.id} value={s.id}>{s.name_ar}{s.start_time ? ` (${s.start_time.slice(0, 5)})` : ''}</option>)}
          </select>
        </label>
        <label className="text-xs">السبب<input className="input" value={f.reason} onChange={(e) => setF({ ...f, reason: e.target.value })} /></label>
        <div className="text-xs">تبديل مع زميل (اختياري)<EmployeePicker value={swap} onChange={setSwap} placeholder="زميل" /></div>
        <button className="btn-primary" onClick={submit}>حفظ</button>
      </div>
      {list.length > 0 && (
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr><th className="p-2 text-start">الفترة</th><th className="p-2 text-start">الوردية</th><th className="p-2 text-start">مع</th><th className="p-2 text-start">السبب</th><th /></tr></thead>
          <tbody>{list.map((o) => (
            <tr key={o.id} className="border-t">
              <td className="p-2" dir="ltr">{o.start_date}{o.end_date !== o.start_date ? ` → ${o.end_date}` : ''}</td>
              <td className="p-2">{o.new_shift_name}</td><td className="p-2">{o.swapped_with_name || '—'}</td>
              <td className="p-2 text-xs">{o.reason}</td>
              <td className="p-2">{!o.mirror_of && <button className="text-red-600" onClick={() => cancel(o.id)} aria-label="إلغاء"><X size={16} /></button>}</td>
            </tr>))}</tbody>
        </table>
      )}
    </div>
  );
}
