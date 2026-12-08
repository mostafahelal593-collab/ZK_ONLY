import { useEffect, useState } from 'react';
import { leavesApi, rows, type EmpOption } from '@/api/leaves';

/** اختيار موظف بالبحث (الاسم أو الكود). */
export default function EmployeePicker({ value, onChange, placeholder = 'ابحث عن موظف…' }: {
  value: { id: number; name: string } | null; onChange: (v: { id: number; name: string } | null) => void; placeholder?: string;
}) {
  const [q, setQ] = useState('');
  const [opts, setOpts] = useState<EmpOption[]>([]);
  useEffect(() => {
    if (q.trim().length < 2) { setOpts([]); return; }
    const t = setTimeout(() => { leavesApi.searchEmployees(q.trim()).then((d) => setOpts(rows(d))).catch(() => setOpts([])); }, 300);
    return () => clearTimeout(t);
  }, [q]);
  if (value) {
    return (
      <div className="flex items-center gap-2 input bg-slate-50">
        <span className="flex-1 truncate">{value.name}</span>
        <button type="button" className="text-xs text-red-600" onClick={() => onChange(null)}>تغيير</button>
      </div>
    );
  }
  return (
    <div className="relative">
      <input className="input" placeholder={placeholder} value={q} onChange={(e) => setQ(e.target.value)} />
      {opts.length > 0 && (
        <div className="absolute z-20 mt-1 w-full max-h-60 overflow-y-auto bg-white border rounded-lg shadow">
          {opts.map((o) => (
            <button type="button" key={o.id} className="block w-full text-start px-3 py-2 text-sm hover:bg-slate-50"
              onClick={() => { onChange({ id: o.id, name: `${o.name_ar} (${o.employee_id})` }); setQ(''); setOpts([]); }}>
              {o.name_ar} <span className="text-slate-400">({o.employee_id})</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
