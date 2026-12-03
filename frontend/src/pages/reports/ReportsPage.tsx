import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Download } from 'lucide-react';
import SearchFilter, { Filters } from '@/components/common/SearchFilter';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import { useTransactionsQuery, type Any } from '@/store/api';
import { daysAgo, today } from '@/utils/dateUtils';
import { minutes } from '@/utils/formatters';

interface Row { id: number; code: string; name: string; present: number; late: number; absent: number; missing: number; lateMin: number; workMin: number }

/** تقرير ملخص الحضور لكل موظف خلال فترة، مع تصدير CSV */
export default function ReportsPage() {
  const { t } = useTranslation();
  const [f, setF] = useState<Filters>({ date_from: daysAgo(29), date_to: today() });
  const { data, isLoading } = useTransactionsQuery({
    employee__branch: f.branch, employee__department: f.department, search: f.search, from: f.date_from, to: f.date_to, page_size: 5000,
  });

  const rows = useMemo(() => {
    const m: Record<number, Row> = {};
    (data?.results || []).forEach((r: Any) => {
      const x = (m[r.employee] ||= { id: r.employee, code: r.employee_code, name: r.employee_name, present: 0, late: 0, absent: 0, missing: 0, lateMin: 0, workMin: 0 });
      if (['present', 'late', 'early_departure', 'missing_checkout'].includes(r.status)) x.present++;
      if (r.status === 'late') x.late++;
      if (r.status === 'absent') x.absent++;
      if (r.status === 'missing_checkout') x.missing++;
      x.lateMin += r.late_minutes || 0; x.workMin += r.actual_work_minutes || 0;
    });
    return Object.values(m).sort((a, b) => b.absent - a.absent || b.lateMin - a.lateMin);
  }, [data]);

  const exportCsv = () => {
    const head = ['الرقم', 'الاسم', 'أيام الحضور', 'مرات التأخير', 'الغياب', 'خروج مفقود', 'دقائق التأخير', 'دقائق العمل'];
    const lines = rows.map((r) => [r.code, r.name, r.present, r.late, r.absent, r.missing, r.lateMin, r.workMin].join(','));
    const blob = new Blob(['\ufeff' + [head.join(','), ...lines].join('\n')], { type: 'text/csv;charset=utf-8' });
    const a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = `attendance_${f.date_from}_${f.date_to}.csv`; a.click();
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-extrabold text-brand-900">{t('rep.title')}</h1>
        <button className="btn-primary" onClick={exportCsv} disabled={!rows.length}><Download size={16} />{t('rep.export')}</button>
      </div>
      <SearchFilter value={f} onChange={setF} showDates />
      <div className="card !p-0 overflow-x-auto">
        <h3 className="font-bold p-4">{t('rep.summary')} ({f.date_from} → {f.date_to})</h3>
        {isLoading ? <LoadingSpinner /> : (
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-slate-600">
              <tr>{['الرقم', 'الاسم', 'الحضور', 'التأخير', 'الغياب', 'خروج مفقود', 'إجمالي التأخير', 'ساعات العمل'].map((h) => <th key={h} className="p-3 text-start">{h}</th>)}</tr>
            </thead>
            <tbody>
              {rows.length === 0 && <tr><td colSpan={8} className="text-center p-8 text-slate-400">{t('common.noData')}</td></tr>}
              {rows.map((r) => (
                <tr key={r.id} className="border-t hover:bg-slate-50">
                  <td className="p-3">{r.code}</td><td className="p-3 font-semibold">{r.name}</td>
                  <td className="p-3 text-green-700">{r.present}</td><td className="p-3 text-yellow-700">{r.late}</td>
                  <td className="p-3 text-red-700">{r.absent}</td><td className="p-3 text-purple-700">{r.missing}</td>
                  <td className="p-3">{minutes(r.lateMin)}</td><td className="p-3">{minutes(r.workMin)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
