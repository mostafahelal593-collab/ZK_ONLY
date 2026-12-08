/** تقارير مجمعة عبر الفروع لشهر محدد. */
import { useEffect, useState } from 'react';
import { orgApi, money, type BranchSummary } from '@/api/hr';
import { MonthPicker, Stat, Empty, Th, now, toastErr } from '@/components/common/ui';

export default function BranchesPage() {
  const [{ y, m }, setYM] = useState(now());
  const [list, setList] = useState<BranchSummary[]>([]);
  useEffect(() => { orgApi.branchesSummary(y, m).then((r) => setList(r.branches)).catch(toastErr); }, [y, m]);
  const sum = (k: keyof BranchSummary) => list.reduce((a, b) => a + Number(b[k] || 0), 0);
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-extrabold text-brand-900">الفروع</h1>
        <MonthPicker year={y} month={m} onChange={(yy, mm) => setYM({ y: yy, m: mm })} />
      </div>
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="عدد الفروع" value={list.length} />
        <Stat label="الموظفون" value={sum('employees')} tone="accent" />
        <Stat label="خصومات معتمدة" value={money(sum('approved_deductions'))} tone="red" />
        <Stat label="صافي المرتبات" value={money(sum('payroll_net'))} tone="green" />
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm"><thead className="bg-slate-50"><tr>
          <Th>الفرع</Th><Th>المدير</Th><Th>العنوان</Th><Th>السياسة الافتراضية</Th><Th>الموظفون</Th><Th>الأقسام</Th><Th>أيام حضور</Th><Th>أيام غياب</Th>
          <Th>أيام تأخير</Th><Th>دقائق تأخير</Th><Th>ساعات إضافي</Th><Th>معدل الحضور</Th><Th>خصومات معتمدة</Th><Th>صافي المرتبات</Th></tr></thead>
          <tbody>{list.length ? list.map((b) => (
            <tr key={b.id} className="border-t"><td className="p-2 font-semibold">{b.name}<div className="text-xs text-slate-400">{b.code} {b.company && `— ${b.company}`}</div></td>
              <td className="p-2">{b.manager || '—'}</td><td className="p-2">{b.address || '—'}</td><td className="p-2">{b.default_policy || '—'}</td>
              <td className="p-2">{b.employees}</td><td className="p-2">{b.departments}</td><td className="p-2">{b.present_days}</td><td className="p-2">{b.absent_days}</td>
              <td className="p-2">{b.late_days}</td><td className="p-2">{b.late_minutes}</td><td className="p-2">{b.overtime_hours}</td>
              <td className="p-2"><div className="w-24 bg-slate-100 rounded-full h-2"><div className="bg-primary-light h-2 rounded-full" style={{ width: `${Math.min(100, b.attendance_rate)}%` }} /></div>{b.attendance_rate}%</td>
              <td className="p-2">{money(b.approved_deductions)}</td><td className="p-2 font-bold">{money(b.payroll_net)}</td></tr>
          )) : <Empty cols={14} text="لا توجد فروع" />}</tbody></table>
      </div>
    </div>
  );
}
