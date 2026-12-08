/** النسخ الاحتياطي: إنشاء ZIP (قاعدة البيانات + media) وتنزيل النسخ السابقة. */
import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { DatabaseBackup, Download } from 'lucide-react';
import { systemApi } from '@/api/hr';
import { downloadFile } from '@/api/schedules';
import { Empty, Th, toastErr } from '@/components/common/ui';

const size = (b: number) => b > 1048576 ? `${(b / 1048576).toFixed(1)} MB` : `${(b / 1024).toFixed(0)} KB`;

export default function BackupPage() {
  const [d, setD] = useState<{ dir: string; backups: { name: string; size: number; created: string }[] }>({ dir: '', backups: [] });
  const [busy, setBusy] = useState(false);
  const load = () => systemApi.backups().then(setD).catch(toastErr);
  useEffect(() => { load(); }, []);
  const create = async () => {
    setBusy(true);
    try { const r = await systemApi.createBackup(); toast.success(`تم إنشاء ${r.name}`); load(); } catch (e) { toastErr(e); } finally { setBusy(false); }
  };
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold text-brand-900">النسخ الاحتياطي</h1>
        <button className="btn btn-primary" disabled={busy} onClick={create}><DatabaseBackup size={16} />{busy ? 'جارٍ الإنشاء…' : 'نسخة احتياطية الآن'}</button>
      </div>
      <div className="card text-sm text-slate-600">النسخة تحتوي قاعدة البيانات كاملة + ملفات الوسائط مضغوطة ZIP. يتم أخذ نسخة تلقائية يومياً بعد الساعة 3 فجراً في: <span dir="ltr" className="font-mono">{d.dir}</span></div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>الملف</Th><Th>الحجم</Th><Th>التاريخ</Th><Th /></tr></thead>
          <tbody>{d.backups.length ? d.backups.map((b) => (
            <tr key={b.name} className="border-t"><td className="p-2 font-mono" dir="ltr">{b.name}</td><td className="p-2">{size(b.size)}</td>
              <td className="p-2" dir="ltr">{b.created?.replace('T', ' ').slice(0, 19)}</td>
              <td className="p-2"><button className="btn btn-outline !py-1" onClick={() => downloadFile(`/system/backups/${b.name}/`, b.name).catch(toastErr)}><Download size={14} />تنزيل</button></td></tr>
          )) : <Empty cols={4} text="لا توجد نسخ بعد" />}</tbody></table>
      </div>
    </div>
  );
}
