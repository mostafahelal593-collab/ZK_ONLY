/** بوابة الموظف: حضوري، خصوماتي، أرصدتي، أذوناتي، كشوف مرتباتي. */
import { useEffect, useState, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { portalApi, money, type Portal } from '@/api/hr';
import { Badge, Stat, MonthPicker, Empty, Th, now, toastErr } from '@/components/common/ui';

function Section({ title, children }: { title: string; children: ReactNode }) {
  return <div className="card overflow-x-auto"><h3 className="font-bold text-brand-900 mb-3">{title}</h3>{children}</div>;
}

export default function MyAttendancePage() {
  const [{ y, m }, setYM] = useState(now());
  const [d, setD] = useState<Portal | null>(null);
  useEffect(() => { portalApi.me(y, m).then(setD).catch(toastErr); }, [y, m]);
  const t = d?.totals;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-extrabold text-brand-900">حضوري</h1>
          {d?.employee && <p className="text-sm text-slate-500">{d.employee.name} — {d.employee.code} — {d.employee.department} {d.employee.branch && `— ${d.employee.branch}`}</p>}
        </div>
        <MonthPicker year={y} month={m} onChange={(yy, mm) => setYM({ y: yy, m: mm })} />
      </div>
      {d && !d.employee && <div className="card text-amber-700">حسابك غير مربوط بموظف — تواصل مع الموارد البشرية.</div>}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat label="دقائق التأخير" value={t?.late_minutes ?? 0} tone="amber" />
        <Stat label="أيام الغياب" value={t?.absent_days ?? 0} tone="red" />
        <Stat label="خصومات معتمدة" value={money(t?.deductions_approved)} tone="red" />
        <Stat label="خصومات قيد المراجعة" value={money(t?.deductions_pending)} tone="accent" />
      </div>
      <Section title="سجل الحضور">
        <table className="w-full text-sm"><thead className="bg-slate-50"><tr>
          <Th>التاريخ</Th><Th>الوردية</Th><Th>دخول</Th><Th>خروج</Th><Th>تأخير</Th><Th>خروج مبكر</Th><Th>إضافي</Th><Th>الحالة</Th></tr></thead>
          <tbody>{d?.attendance.length ? d.attendance.map((a) => (
            <tr key={a.date} className="border-t"><td className="p-2">{a.date}</td><td className="p-2">{a.shift}</td><td className="p-2">{a.check_in || '—'}</td>
              <td className="p-2">{a.check_out || '—'}</td><td className="p-2">{a.late_minutes}</td><td className="p-2">{a.early_minutes}</td>
              <td className="p-2">{a.overtime_minutes}</td><td className="p-2"><Badge status={a.status} label={a.status_display} /></td></tr>
          )) : <Empty cols={8} />}</tbody></table>
      </Section>
      <div className="grid lg:grid-cols-2 gap-4">
        <Section title="خصوماتي">
          <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>التاريخ</Th><Th>المخالفة</Th><Th>الدقائق</Th><Th>القيمة</Th><Th>الحالة</Th></tr></thead>
            <tbody>{d?.deductions.length ? d.deductions.map((x) => (
              <tr key={x.id} className="border-t"><td className="p-2">{x.date}</td><td className="p-2">{x.violation}</td><td className="p-2">{x.minutes}</td>
                <td className="p-2">{money(x.amount)}</td><td className="p-2"><Badge status={x.status} label={x.status_display} /></td></tr>
            )) : <Empty cols={5} />}</tbody></table>
          <Link to="/objections" className="text-sm text-primary-light font-semibold mt-2 inline-block">اعتراض على خصم أو سجل ←</Link>
        </Section>
        <Section title="أرصدة الإجازات">
          <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>النوع</Th><Th>المخصص</Th><Th>المستخدم</Th><Th>معلق</Th><Th>المتبقي</Th></tr></thead>
            <tbody>{d?.leave_balances.length ? d.leave_balances.map((b) => (
              <tr key={b.leave_type} className="border-t"><td className="p-2">{b.leave_type}</td><td className="p-2">{b.allocated}</td><td className="p-2">{b.used}</td>
                <td className="p-2">{b.pending}</td><td className="p-2 font-bold">{b.remaining}</td></tr>
            )) : <Empty cols={5} />}</tbody></table>
        </Section>
        <Section title="طلبات الإجازة">
          <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>النوع</Th><Th>من</Th><Th>إلى</Th><Th>الأيام</Th><Th>الحالة</Th></tr></thead>
            <tbody>{d?.leave_requests.length ? d.leave_requests.map((r) => (
              <tr key={r.id} className="border-t"><td className="p-2">{r.type}</td><td className="p-2">{r.from}</td><td className="p-2">{r.to}</td>
                <td className="p-2">{r.days}</td><td className="p-2"><Badge status={r.status} label={r.status_display} /></td></tr>
            )) : <Empty cols={5} />}</tbody></table>
        </Section>
        <Section title="الأذون">
          <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>النوع</Th><Th>التاريخ</Th><Th>الدقائق</Th><Th>الحالة</Th></tr></thead>
            <tbody>{d?.permission_requests.length ? d.permission_requests.map((r) => (
              <tr key={r.id} className="border-t"><td className="p-2">{r.type}</td><td className="p-2">{r.date}</td><td className="p-2">{r.minutes}</td>
                <td className="p-2"><Badge status={r.status} label={r.status_display} /></td></tr>
            )) : <Empty cols={4} />}</tbody></table>
        </Section>
      </div>
      <Section title="كشوف المرتبات">
        <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>الشهر</Th><Th>الصافي</Th><Th>الحالة</Th><Th /></tr></thead>
          <tbody>{d?.payrolls.length ? d.payrolls.map((p) => (
            <tr key={p.id} className="border-t"><td className="p-2">{p.month}/{p.year}</td><td className="p-2 font-bold">{money(p.net)}</td>
              <td className="p-2"><Badge status={p.status} label={p.status_display} /></td>
              <td className="p-2">{d.employee && <Link className="text-primary-light font-semibold" to={`/payslip/${d.employee.id}/${p.year}/${p.month}`}>عرض الكشف</Link>}</td></tr>
          )) : <Empty cols={4} />}</tbody></table>
      </Section>
    </div>
  );
}
