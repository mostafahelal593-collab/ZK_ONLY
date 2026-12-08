/** سجل التدقيق (Admin): المستخدم / الإجراء / الجدول / قبل / بعد / التاريخ مع فلاتر. */
import { useEffect, useState } from 'react';
import { systemApi, type AuditRow } from '@/api/hr';
import { Empty, Th, toastErr } from '@/components/common/ui';

const J = ({ v }: { v: unknown }) => v == null || (typeof v === 'object' && !Object.keys(v as object).length) ? <span className="text-slate-400">—</span>
  : <pre dir="ltr" className="text-[11px] bg-slate-50 rounded p-1 max-w-xs max-h-32 overflow-auto whitespace-pre-wrap">{JSON.stringify(v, null, 1)}</pre>;

export default function AuditLogPage() {
  const [f, setF] = useState({ user: '', model_name: '', action: '', from_date: '', to_date: '' });
  const [page, setPage] = useState(1);
  const [data, setData] = useState<{ count: number; results: AuditRow[] }>({ count: 0, results: [] });
  useEffect(() => { systemApi.audit({ ...f, page }).then(setData).catch(toastErr); }, [f, page]);
  const set = (k: keyof typeof f, v: string) => { setPage(1); setF({ ...f, [k]: v }); };
  const pages = Math.max(1, Math.ceil(data.count / 50));
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900">سجل التدقيق</h1>
      <div className="card grid grid-cols-2 md:grid-cols-5 gap-2">
        <input className="input" placeholder="رقم المستخدم" value={f.user} onChange={(e) => set('user', e.target.value)} />
        <input className="input" placeholder="الجدول (مثال: MonthlyPayroll)" value={f.model_name} onChange={(e) => set('model_name', e.target.value)} />
        <input className="input" list="audit-actions" placeholder="الإجراء (كل الإجراءات)" value={f.action} onChange={(e) => set('action', e.target.value)} />
        <datalist id="audit-actions">{['create', 'update', 'delete', 'approve', 'reject', 'lock', 'reopen', 'login', 'export'].map((a) => <option key={a} value={a} />)}</datalist>
        <input type="date" className="input" value={f.from_date} onChange={(e) => set('from_date', e.target.value)} title="من" />
        <input type="date" className="input" value={f.to_date} onChange={(e) => set('to_date', e.target.value)} title="إلى" />
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>التاريخ</Th><Th>المستخدم</Th><Th>الإجراء</Th><Th>الجدول</Th><Th>السجل</Th><Th>القيمة قبل</Th><Th>القيمة بعد</Th></tr></thead>
          <tbody>{data.results.length ? data.results.map((r) => (
            <tr key={r.id} className="border-t align-top"><td className="p-2 whitespace-nowrap" dir="ltr">{r.timestamp?.replace('T', ' ').slice(0, 19)}</td>
              <td className="p-2">{r.username || r.user_name || r.user || '—'}</td><td className="p-2">{r.action}</td><td className="p-2">{r.model_name}</td>
              <td className="p-2">{r.object_id ?? '—'}{r.description && <div className="text-xs text-slate-500">{r.description}</div>}</td>
              <td className="p-2"><J v={r.previous_data} /></td><td className="p-2"><J v={r.new_data} /></td></tr>
          )) : <Empty cols={7} />}</tbody></table>
        <div className="flex items-center justify-between mt-3 text-sm">
          <span>الإجمالي: {data.count}</span>
          <div className="flex gap-2 items-center"><button className="btn btn-outline !py-1" disabled={page <= 1} onClick={() => setPage(page - 1)}>السابق</button>
            {page} / {pages}<button className="btn btn-outline !py-1" disabled={page >= pages} onClick={() => setPage(page + 1)}>التالي</button></div>
        </div>
      </div>
    </div>
  );
}
