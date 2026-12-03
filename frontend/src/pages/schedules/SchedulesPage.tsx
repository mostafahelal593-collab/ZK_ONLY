import { useEffect, useMemo, useRef, useState } from 'react';
import toast from 'react-hot-toast';
import { CalendarDays, Download, RefreshCw, Save, Upload, UserCog } from 'lucide-react';
import {
  Dept, Entry, MONTHS, MonthlyGrid, ShiftType, UploadResult, WEEKDAYS, downloadFile, schedulesApi, templatePath,
} from '@/api/schedules';

type Cell = { shift_type: number | null; leave_note: string; exists: boolean };
const key = (emp: number, date: string) => `${emp}|${date}`;
const pad = (n: number) => String(n).padStart(2, '0');

export default function SchedulesPage() {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [dept, setDept] = useState<number | ''>('');
  const [depts, setDepts] = useState<Dept[]>([]);
  const [shifts, setShifts] = useState<ShiftType[]>([]);
  const [grid, setGrid] = useState<MonthlyGrid | null>(null);
  const [cells, setCells] = useState<Record<string, Cell>>({});
  const [dirty, setDirty] = useState<Record<string, Cell & { clear?: boolean }>>({});
  const [busy, setBusy] = useState(false);
  const [upload, setUpload] = useState<UploadResult | null>(null);
  const [assign, setAssign] = useState({ employee: '', shift_type: '', effective_from: `${now.getFullYear()}-${pad(now.getMonth() + 1)}-01` });
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    Promise.all([schedulesApi.departments(), schedulesApi.shifts()]).then(([d, s]) => {
      setDepts(d); setShifts(s.filter((x) => x.is_active));
      if (d.length === 1) setDept(d[0].id);
    }).catch((e) => toast.error(e.message));
  }, []);

  const load = async () => {
    if (Object.keys(dirty).length && !confirm('توجد تعديلات غير محفوظة، هل تريد تجاهلها؟')) return;
    setBusy(true);
    try {
      const g = await schedulesApi.monthly({ year, month, department_id: dept });
      const c: Record<string, Cell> = {};
      g.entries.forEach((e) => { c[key(e.employee, e.date)] = { shift_type: e.shift_type, leave_note: e.leave_note, exists: true }; });
      setGrid(g); setCells(c); setDirty({});
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };
  useEffect(() => { if (dept !== '' || depts.length === 0) load(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [year, month, dept]);

  const dates = useMemo(() => grid ? Array.from({ length: grid.days }, (_, i) => `${grid.year}-${pad(grid.month)}-${pad(i + 1)}`) : [], [grid]);
  const cellOf = (emp: number, d: string): Cell | undefined => dirty[key(emp, d)] ?? cells[key(emp, d)];

  const setCell = (emp: number, d: string, value: string, note?: string) => {
    const k = key(emp, d);
    let c: Cell & { clear?: boolean };
    if (value === '') c = { shift_type: null, leave_note: '', exists: false, clear: true };
    else if (value === 'A') c = { shift_type: null, leave_note: '', exists: true };
    else if (value === 'L') c = { shift_type: null, leave_note: note ?? (cellOf(emp, d)?.leave_note || 'إجازة'), exists: true };
    else c = { shift_type: Number(value.slice(2)), leave_note: '', exists: true };
    setDirty((p) => ({ ...p, [k]: c }));
  };
  const selectValue = (c?: Cell) => !c || !c.exists ? '' : c.shift_type ? `s:${c.shift_type}` : c.leave_note ? 'L' : 'A';

  const fillRow = (emp: number, value: string) => {
    if (!value) return;
    dates.forEach((d) => {
      const wd = (new Date(`${d}T00:00:00Z`).getUTCDay() + 6) % 7; // 0 = الإثنين
      setCell(emp, d, wd === 4 && value.startsWith('s:') ? 'L' : value, wd === 4 && value.startsWith('s:') ? 'راحة' : undefined);
    });
  };

  const save = async () => {
    const entries = Object.entries(dirty).map(([k, c]) => {
      const [emp, date] = k.split('|');
      return { employee: Number(emp), date, shift_type: c.shift_type, leave_note: c.leave_note, clear: !!c.clear } as Entry & { clear: boolean };
    });
    if (!entries.length) { toast('لا توجد تعديلات'); return; }
    setBusy(true);
    try {
      const r = await schedulesApi.saveCells(entries);
      toast.success(`تم حفظ ${r.saved} خلية${r.deleted ? ` وحذف ${r.deleted}` : ''}`);
      if (r.errors.length) toast.error(`${r.errors.length} خلية لم تُحفظ: ${r.errors[0].error}`);
      setDirty({});
      await (async () => { const g = await schedulesApi.monthly({ year, month, department_id: dept }); const c: Record<string, Cell> = {}; g.entries.forEach((e) => { c[key(e.employee, e.date)] = { shift_type: e.shift_type, leave_note: e.leave_note, exists: true }; }); setGrid(g); setCells(c); })();
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };

  const onUpload = async (f?: File) => {
    if (!f) return;
    setBusy(true);
    try {
      const r = await schedulesApi.upload(f);
      setUpload(r);
      toast.success(`تم حفظ ${r.saved} صف من ${r.total_rows}`);
      setDirty({}); await load();
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); if (fileRef.current) fileRef.current.value = ''; }
  };

  const doAssign = async () => {
    if (!assign.employee || !assign.shift_type) { toast.error('اختر الموظف والشيفت'); return; }
    try {
      await schedulesApi.assign({ employee: Number(assign.employee), shift_type: Number(assign.shift_type), effective_from: assign.effective_from });
      toast.success('تم تعيين الشيفت الثابت'); load();
    } catch (e) { toast.error((e as Error).message); }
  };

  const shiftShort = (id: number | null) => shifts.find((s) => s.id === id)?.name || '';
  const dirtyCount = Object.keys(dirty).length;

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-primary flex items-center gap-2"><CalendarDays /> الجدول الشهري</h1>

      <div className="card flex flex-wrap items-end gap-3">
        <div><label className="label">الشهر</label>
          <select className="input" value={month} onChange={(e) => setMonth(Number(e.target.value))}>{MONTHS.map((m, i) => <option key={i} value={i + 1}>{m}</option>)}</select></div>
        <div><label className="label">السنة</label><input type="number" className="input w-28" value={year} onChange={(e) => setYear(Number(e.target.value))} /></div>
        <div><label className="label">القسم</label>
          <select className="input" value={dept} onChange={(e) => setDept(e.target.value ? Number(e.target.value) : '')}>
            <option value="">— اختر القسم —</option>{depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select></div>
        <button className="btn-outline flex items-center gap-2" onClick={load} disabled={busy}><RefreshCw size={16} /> تحديث</button>
        <button className="btn-primary flex items-center gap-2" onClick={save} disabled={busy || !dirtyCount}><Save size={16} /> حفظ {dirtyCount ? `(${dirtyCount})` : ''}</button>
        <div className="flex-1" />
        <button className="btn-outline flex items-center gap-2" disabled={!dept}
          onClick={() => downloadFile(templatePath({ year, month, department_id: dept }), `schedule_${year}_${pad(month)}.xlsx`).catch((e) => toast.error(e.message))}>
          <Download size={16} /> قالب Excel</button>
        <input ref={fileRef} type="file" accept=".xlsx,.csv" className="hidden" onChange={(e) => onUpload(e.target.files?.[0])} />
        <button className="btn-primary flex items-center gap-2" onClick={() => fileRef.current?.click()} disabled={busy}><Upload size={16} /> رفع Excel / CSV</button>
      </div>

      <p className="text-xs text-gray-500">أعمدة الملف: <span dir="ltr">employee_id, date (YYYY-MM-DD), shift_name, leave_note</span> — الخلية الفارغة (بدون شيفت وبدون ملاحظة) = غياب. في الجدول: "—" يعني لا يوجد إدخال (يُستخدم الشيفت الثابت إن وُجد)، و"إجازة/نص" لكتابة إجازة أو "راحة".</p>

      {upload && (
        <div className="card text-sm">
          <b>نتيجة الرفع:</b> {upload.total_rows} صف — حُفظ {upload.saved} — غياب {upload.absent_cells} — أخطاء {upload.error_count}
          {upload.errors.length > 0 && <ul className="mt-2 max-h-40 overflow-y-auto text-red-600 list-disc ps-5">{upload.errors.map((e, i) => <li key={i}>صف {e.row}: {e.error}</li>)}</ul>}
        </div>
      )}

      {grid && grid.employees.length > 0 && (
        <div className="card flex flex-wrap items-end gap-3">
          <UserCog className="text-primary" />
          <div><label className="label">تعيين شيفت ثابت لموظف</label>
            <select className="input" value={assign.employee} onChange={(e) => setAssign({ ...assign, employee: e.target.value })}>
              <option value="">الموظف</option>{grid.employees.map((e) => <option key={e.id} value={e.id}>{e.name}</option>)}
            </select></div>
          <div><label className="label">الشيفت</label>
            <select className="input" value={assign.shift_type} onChange={(e) => setAssign({ ...assign, shift_type: e.target.value })}>
              <option value="">الشيفت</option>{shifts.filter((s) => s.shift_category === 'FIXED').map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select></div>
          <div><label className="label">ساري من</label><input type="date" className="input" value={assign.effective_from} onChange={(e) => setAssign({ ...assign, effective_from: e.target.value })} /></div>
          <button className="btn-outline" onClick={doAssign}>تعيين</button>
        </div>
      )}

      <div className="card overflow-auto max-h-[70vh] p-0">
        {busy && !grid ? <p className="p-4 text-gray-500">جاري التحميل...</p> : !grid || grid.employees.length === 0 ? (
          <p className="p-4 text-gray-500">{dept === '' ? 'اختر القسم لعرض الجدول' : 'لا يوجد موظفون في هذا القسم'}</p>
        ) : (
          <table className="text-xs border-collapse">
            <thead className="sticky top-0 bg-white z-10">
              <tr>
                <th className="p-2 sticky start-0 bg-white border min-w-[180px] text-start">الموظف</th>
                <th className="p-1 border">ملء الشهر</th>
                {dates.map((d) => {
                  const wd = (new Date(`${d}T00:00:00Z`).getUTCDay() + 6) % 7;
                  return <th key={d} className={`p-1 border min-w-[92px] ${wd === 4 ? 'bg-blue-50' : ''}`}>{Number(d.slice(8))}<div className="font-normal text-gray-400">{WEEKDAYS[wd]}</div></th>;
                })}
              </tr>
            </thead>
            <tbody>
              {grid.employees.map((emp) => (
                <tr key={emp.id}>
                  <td className="p-2 sticky start-0 bg-white border">
                    <div className="font-semibold">{emp.name}</div>
                    <div className="text-gray-400">{emp.employee_id}{emp.fixed_shift && ` • ثابت: ${emp.fixed_shift}`}</div>
                  </td>
                  <td className="p-1 border">
                    <select className="input !py-1 !text-xs" value="" onChange={(e) => fillRow(emp.id, e.target.value)}>
                      <option value="">…</option>{shifts.map((s) => <option key={s.id} value={`s:${s.id}`}>{s.name}</option>)}
                    </select>
                  </td>
                  {dates.map((d) => {
                    const c = cellOf(emp.id, d);
                    const v = selectValue(c);
                    const isDirty = !!dirty[key(emp.id, d)];
                    return (
                      <td key={d} className={`p-1 border align-top ${isDirty ? 'bg-yellow-50' : v === 'A' ? 'bg-red-50' : v === 'L' ? 'bg-green-50' : ''}`}>
                        <select className="w-full bg-transparent text-xs" value={v} title={c?.shift_type ? shiftShort(c.shift_type) : c?.leave_note}
                          onChange={(e) => setCell(emp.id, d, e.target.value)}>
                          <option value="">—</option>
                          {shifts.map((s) => <option key={s.id} value={`s:${s.id}`}>{s.name}</option>)}
                          <option value="L">إجازة / نص</option>
                          <option value="A">غياب</option>
                        </select>
                        {v === 'L' && (
                          <input className="w-full mt-1 border rounded px-1 text-xs" maxLength={100} value={c?.leave_note || ''}
                            onChange={(e) => setCell(emp.id, d, 'L', e.target.value)} />
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
