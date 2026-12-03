import { Fragment, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Calculator, ChevronDown, ChevronUp, FileSpreadsheet, RefreshCw } from 'lucide-react';
import { CalcResult, Dept, MONTHS, downloadFile, exportPath, hm, schedulesApi } from '@/api/schedules';

export default function AttendanceReportPage() {
  const now = new Date();
  const [year, setYear] = useState(now.getFullYear());
  const [month, setMonth] = useState(now.getMonth() + 1);
  const [dept, setDept] = useState<number | ''>('');
  const [depts, setDepts] = useState<Dept[]>([]);
  const [rows, setRows] = useState<CalcResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState<number | null>(null);
  const [details, setDetails] = useState<Record<number, CalcResult>>({});

  useEffect(() => {
    schedulesApi.departments().then((d) => { setDepts(d); if (d.length === 1) setDept(d[0].id); }).catch((e) => toast.error(e.message));
  }, []);

  const loadResults = async () => {
    try { setRows(await schedulesApi.results({ year, month, department_id: dept })); setDetails({}); setOpen(null); }
    catch (e) { toast.error((e as Error).message); }
  };
  useEffect(() => { loadResults(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [year, month, dept]);

  const calculate = async () => {
    if (dept === '') { toast.error('اختر القسم'); return; }
    setBusy(true);
    try {
      const r = await schedulesApi.calculate({ department_id: dept, year, month });
      toast.success(`تم حساب ${r.count} موظف`);
      await loadResults();
    } catch (e) { toast.error((e as Error).message); } finally { setBusy(false); }
  };

  const toggle = async (r: CalcResult) => {
    if (open === r.id) { setOpen(null); return; }
    setOpen(r.id);
    if (!details[r.id]) {
      try {
        const [d] = await schedulesApi.results({ year, month, employee_id: r.employee_code, details: 1 });
        if (d) setDetails((p) => ({ ...p, [r.id]: d }));
      } catch (e) { toast.error((e as Error).message); }
    }
  };

  const total = (f: (r: CalcResult) => number) => rows.reduce((s, r) => s + f(r), 0);

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-primary flex items-center gap-2"><Calculator /> تقرير الحضور الشهري</h1>
      <div className="card flex flex-wrap items-end gap-3">
        <div><label className="label">القسم</label>
          <select className="input" value={dept} onChange={(e) => setDept(e.target.value ? Number(e.target.value) : '')}>
            <option value="">— اختر القسم —</option>{depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
          </select></div>
        <div><label className="label">الشهر</label>
          <select className="input" value={month} onChange={(e) => setMonth(Number(e.target.value))}>{MONTHS.map((m, i) => <option key={i} value={i + 1}>{m}</option>)}</select></div>
        <div><label className="label">السنة</label><input type="number" className="input w-28" value={year} onChange={(e) => setYear(Number(e.target.value))} /></div>
        <button className="btn-primary flex items-center gap-2" onClick={calculate} disabled={busy}>
          {busy ? <RefreshCw size={16} className="animate-spin" /> : <Calculator size={16} />} احسب</button>
        <button className="btn-outline flex items-center gap-2" disabled={!rows.length}
          onClick={() => downloadFile(exportPath({ year, month, department_id: dept }), `attendance_${year}_${String(month).padStart(2, '0')}.xlsx`).catch((e) => toast.error(e.message))}>
          <FileSpreadsheet size={16} /> تصدير Excel</button>
      </div>
      <p className="text-xs text-gray-500">السماح 15 دقيقة على الحضور والانصراف. الإضافي = ما بعد نهاية الشيفت + 15 دقيقة. كل القيم بالدقائق/الساعات فقط.</p>

      <div className="card overflow-x-auto">
        {rows.length === 0 ? <p className="text-gray-500">لا توجد نتائج لهذا الشهر — اضغط "احسب"</p> : (
          <table className="w-full text-sm">
            <thead><tr className="text-gray-500 border-b text-center">
              <th className="p-2 text-start">الموظف</th><th className="p-2">أيام الحضور</th><th className="p-2">أيام الغياب</th>
              <th className="p-2">الإجازات</th><th className="p-2">تأخير (دقيقة)</th><th className="p-2">خروج مبكر (دقيقة)</th>
              <th className="p-2">إضافي (ساعة:دقيقة)</th><th className="p-2">إضافي مرجّح</th><th />
            </tr></thead>
            <tbody>
              {rows.map((r) => (
                <Fragment key={r.id}>
                  <tr className="border-b text-center hover:bg-gray-50">
                    <td className="p-2 text-start"><div className="font-semibold">{r.employee_name}</div><div className="text-xs text-gray-400">{r.employee_code}</div></td>
                    <td className="p-2">{r.total_present_days}<span className="text-gray-400"> / {r.total_scheduled_days}</span></td>
                    <td className={`p-2 ${r.total_absent_days ? 'text-red-600 font-bold' : ''}`}>{r.total_absent_days}</td>
                    <td className="p-2">{r.total_leave_days}</td>
                    <td className={`p-2 ${r.total_late_minutes ? 'text-orange-600' : ''}`}>{r.total_late_minutes}</td>
                    <td className={`p-2 ${r.total_early_departure_minutes ? 'text-orange-600' : ''}`}>{r.total_early_departure_minutes}</td>
                    <td className="p-2" dir="ltr">{hm(r.total_overtime_minutes)}</td>
                    <td className="p-2" dir="ltr" title={`عادي ${r.overtime_breakdown.regular || 0}د • سهر ${r.overtime_breakdown.night || 0}د • جمعة ${r.overtime_breakdown.friday || 0}د`}>{hm(r.weighted_overtime_minutes)}</td>
                    <td className="p-2"><button onClick={() => toggle(r)} aria-label="details">{open === r.id ? <ChevronUp size={16} /> : <ChevronDown size={16} />}</button></td>
                  </tr>
                  {open === r.id && (
                    <tr><td colSpan={9} className="bg-gray-50 p-2">
                      {!details[r.id] ? 'جاري التحميل...' : (
                        <table className="w-full text-xs">
                          <thead><tr className="text-gray-500"><th className="p-1">التاريخ</th><th>الحالة</th><th>الشيفت</th><th>حضور</th><th>انصراف</th><th>تأخير</th><th>خروج مبكر</th><th>إضافي</th><th>ملاحظة</th></tr></thead>
                          <tbody>{(details[r.id].daily_details || []).filter((d) => d.status !== 'off' && d.status !== 'future').map((d) => (
                            <tr key={d.date} className="text-center border-t">
                              <td className="p-1" dir="ltr">{d.date}</td><td>{d.status_display}</td><td>{d.shift}</td>
                              <td dir="ltr">{d.check_in}</td><td dir="ltr">{d.check_out}</td><td>{d.late_minutes || ''}</td>
                              <td>{d.early_minutes || ''}</td><td dir="ltr">{d.overtime_minutes ? hm(d.overtime_minutes) : ''}</td><td>{d.note}</td>
                            </tr>))}
                          </tbody>
                        </table>
                      )}
                    </td></tr>
                  )}
                </Fragment>
              ))}
              <tr className="font-bold text-center bg-gray-50">
                <td className="p-2 text-start">الإجمالي ({rows.length})</td>
                <td>{total((r) => r.total_present_days)}</td><td>{total((r) => r.total_absent_days)}</td><td>{total((r) => r.total_leave_days)}</td>
                <td>{total((r) => r.total_late_minutes)}</td><td>{total((r) => r.total_early_departure_minutes)}</td>
                <td dir="ltr">{hm(total((r) => r.total_overtime_minutes))}</td><td dir="ltr">{hm(total((r) => r.weighted_overtime_minutes))}</td><td />
              </tr>
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
