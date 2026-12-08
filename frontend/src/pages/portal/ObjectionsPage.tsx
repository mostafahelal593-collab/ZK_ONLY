/** اعتراضات الموظف: تقديم اعتراض + جدول اعتراضاتي. */
import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Plus, Info } from 'lucide-react';
import { portalApi, rows, OTYPES, type Objection } from '@/api/hr';
import { Badge, Modal, Empty, Th, toastErr } from '@/components/common/ui';

export default function ObjectionsPage() {
  const [list, setList] = useState<Objection[]>([]);
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ objection_type: 'missing_punch', date: new Date().toISOString().slice(0, 10), description: '' });
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const load = () => portalApi.objections({ mine: 'true' }).then((r) => setList(rows(r))).catch(toastErr);
  useEffect(() => { load(); }, []);

  const submit = async () => {
    if (!f.description.trim()) return toast.error('اكتب وصف الاعتراض');
    const fd = new FormData();
    Object.entries(f).forEach(([k, v]) => fd.append(k, v));
    if (file) fd.append('attachment', file);
    setBusy(true);
    try { await portalApi.createObjection(fd); toast.success('تم تقديم الاعتراض'); setOpen(false); setFile(null); setF({ ...f, description: '' }); load(); }
    catch (e) { toastErr(e); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold text-brand-900">اعتراضاتي</h1>
        <button className="btn btn-primary" onClick={() => setOpen(true)}><Plus size={16} />تقديم اعتراض</button>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>النوع</Th><Th>التاريخ</Th><Th>الوصف</Th><Th>الحالة</Th><Th>قرار المراجع</Th><Th>المراجع</Th></tr></thead>
          <tbody>{list.length ? list.map((o) => (
            <tr key={o.id} className="border-t"><td className="p-2">{o.objection_type_display}</td><td className="p-2">{o.date}</td>
              <td className="p-2 max-w-xs truncate" title={o.description}>{o.description}</td>
              <td className="p-2"><Badge status={o.status} label={o.status_display} /></td>
              <td className="p-2">{o.review_note || '—'}</td><td className="p-2">{o.reviewed_by_name || '—'}</td></tr>
          )) : <Empty cols={6} text="لا توجد اعتراضات" />}</tbody></table>
      </div>
      <Modal open={open} title="تقديم اعتراض" onClose={() => setOpen(false)}>
        <div><label className="label">نوع الاعتراض</label>
          <select className="input" value={f.objection_type} onChange={(e) => setF({ ...f, objection_type: e.target.value })}>
            {OTYPES.map((o) => <option key={o.v} value={o.v}>{o.l}</option>)}</select></div>
        <div><label className="label">التاريخ</label><input type="date" className="input" value={f.date} onChange={(e) => setF({ ...f, date: e.target.value })} /></div>
        <div><label className="label">الوصف</label><textarea className="input" rows={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></div>
        <div><label className="label">دليل (اختياري)</label><input type="file" className="input" onChange={(e) => setFile(e.target.files?.[0] || null)} /></div>
        <div className="flex gap-2 items-start bg-sky-50 text-sky-800 rounded-xl p-3 text-sm"><Info size={16} className="mt-0.5" />لن يُطبق أي خصم أثناء فترة المراجعة</div>
        <div className="flex justify-end gap-2"><button className="btn btn-outline" onClick={() => setOpen(false)}>إلغاء</button>
          <button className="btn btn-primary" disabled={busy} onClick={submit}>إرسال</button></div>
      </Modal>
    </div>
  );
}
