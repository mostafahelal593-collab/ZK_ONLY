/** لوحة الإدارة: 7 مؤشرات + معدل الحضور 30 يوم + أكثر 10 تأخراً + آخر البصمات + الإشعارات. */
import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, ResponsiveContainer } from 'recharts';
import { Users, UserCheck, UserX, Clock, Plane, FileClock, Receipt, RefreshCw } from 'lucide-react';
import { orgApi, type AdminDash } from '@/api/hr';
import { Stat, Empty, Th, useBranches, toastErr } from '@/components/common/ui';

export default function AdminDashboardPage() {
  const [branch, setBranch] = useState<number | ''>('');
  const [d, setD] = useState<AdminDash | null>(null);
  const branches = useBranches();
  const load = () => orgApi.dashboard(branch).then(setD).catch(toastErr);
  useEffect(() => { load(); const i = setInterval(load, 60000); return () => clearInterval(i); }, [branch]); // eslint-disable-line react-hooks/exhaustive-deps
  const k = d?.kpi;
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-extrabold text-brand-900">لوحة الإدارة</h1>
        <div className="flex gap-2">
          <select className="input w-44" value={branch} onChange={(e) => setBranch(e.target.value ? Number(e.target.value) : '')}>
            <option value="">كل الفروع</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}
          </select>
          <button className="btn btn-outline" onClick={load}><RefreshCw size={16} />تحديث</button>
        </div>
      </div>
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-7 gap-3">
        <Stat label="الموظفون الكلي" value={k?.total ?? '—'} icon={<Users />} />
        <Stat label="الحاضرون الآن" value={k?.present_now ?? '—'} tone="green" icon={<UserCheck />} />
        <Stat label="الغائبون" value={k?.absent ?? '—'} tone="red" icon={<UserX />} />
        <Stat label="المتأخرون" value={k?.late ?? '—'} tone="amber" icon={<Clock />} />
        <Stat label="في إجازة" value={k?.on_leave ?? '—'} tone="accent" icon={<Plane />} />
        <Stat label="أذون معلقة" value={k?.pending_permissions ?? '—'} tone="amber" icon={<FileClock />} />
        <Stat label="خصومات معلقة" value={k?.pending_deductions ?? '—'} tone="red" icon={<Receipt />} />
      </div>
      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card"><h3 className="font-bold text-brand-900 mb-2">معدل الحضور — آخر 30 يوم (%)</h3>
          <div className="h-64" dir="ltr"><ResponsiveContainer>
            <LineChart data={d?.trend || []}><CartesianGrid strokeDasharray="3 3" /><XAxis dataKey="date" tick={{ fontSize: 10 }} tickFormatter={(v: string) => v.slice(5)} />
              <YAxis domain={[0, 100]} /><Tooltip /><Line type="monotone" dataKey="rate" name="المعدل %" stroke="#0078D7" strokeWidth={2} dot={false} /></LineChart>
          </ResponsiveContainer></div></div>
        <div className="card"><h3 className="font-bold text-brand-900 mb-2">أكثر 10 موظفين تأخراً هذا الشهر (دقائق)</h3>
          <div className="h-64" dir="ltr"><ResponsiveContainer>
            <BarChart data={d?.top_late || []} layout="vertical" margin={{ left: 40 }}><CartesianGrid strokeDasharray="3 3" /><XAxis type="number" />
              <YAxis type="category" dataKey="name" width={120} tick={{ fontSize: 11 }} /><Tooltip /><Bar dataKey="minutes" name="دقائق" fill="#0A1F5C" /></BarChart>
          </ResponsiveContainer></div></div>
      </div>
      <div className="grid lg:grid-cols-3 gap-4">
        <div className="card lg:col-span-2 overflow-x-auto"><h3 className="font-bold text-brand-900 mb-2">آخر 10 بصمات</h3>
          <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>الموظف</Th><Th>الوقت</Th><Th>الجهاز</Th><Th>النوع</Th></tr></thead>
            <tbody>{d?.last_punches.length ? d.last_punches.map((p) => (
              <tr key={p.id} className="border-t"><td className="p-2">{p.employee}</td><td className="p-2" dir="ltr">{p.time?.replace('T', ' ').slice(0, 19)}</td>
                <td className="p-2">{p.device}</td><td className="p-2">{p.punch_type}</td></tr>
            )) : <Empty cols={4} />}</tbody></table></div>
        <div className="card space-y-3"><h3 className="font-bold text-brand-900">الإشعارات</h3>
          <div><div className="text-xs font-bold text-slate-500 mb-1">طلبات إذن جديدة ({d?.new_permissions.length ?? 0})</div>
            {d?.new_permissions.map((p) => <Link key={p.id} to="/leaves" className="block text-sm py-1 border-b hover:text-primary-light">{p.employee} — {p.type} — {p.date}</Link>)}</div>
          <div><div className="text-xs font-bold text-slate-500 mb-1">اعتراضات جديدة ({d?.new_objections.length ?? 0})</div>
            {d?.new_objections.map((o) => <Link key={o.id} to="/objection-reviews" className="block text-sm py-1 border-b hover:text-primary-light">{o.employee} — {o.type} — {o.date}</Link>)}</div>
          {d?.notifications.slice(0, 5).map((n) => <div key={n.id} className="text-sm"><b>{n.title}</b><div className="text-slate-500">{n.body}</div></div>)}
        </div>
      </div>
    </div>
  );
}
