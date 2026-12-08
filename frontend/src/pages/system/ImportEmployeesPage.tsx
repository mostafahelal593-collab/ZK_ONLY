/** استيراد الموظفين من Excel: نموذج → رفع → معاينة → تأكيد → تقرير النتيجة. */
import { useState } from 'react';
import toast from 'react-hot-toast';
import { Download, Upload, CheckCircle2 } from 'lucide-react';
import { systemApi, type ImportRow } from '@/api/hr';
import { downloadFile } from '@/api/schedules';
import { Stat, Empty, Th, toastErr } from '@/components/common/ui';

type Result = Awaited<ReturnType<typeof systemApi.importCommit>>;

export default function ImportEmployeesPage() {
  const [file, setFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<{ rows: ImportRow[]; valid: number; invalid: number } | null>(null);
  const [result, setResult] = useState<Result | null>(null);
  const [busy, setBusy] = useState(false);

  const doPreview = async () => {
    if (!file) return toast.error('اختر ملف Excel');
    setBusy(true); setResult(null);
    try { setPreview(await systemApi.importPreview(file)); } catch (e) { toastErr(e); } finally { setBusy(false); }
  };
  const commit = async () => {
    if (!preview) return;
    setBusy(true);
    try { const r = await systemApi.importCommit(preview.rows.filter((x) => x.ok)); setResult(r); setPreview(null); toast.success(`تم استيراد ${r.created} موظف`); }
    catch (e) { toastErr(e); } finally { setBusy(false); }
  };

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900">استيراد الموظفين من Excel</h1>
      <div className="card flex flex-wrap items-end gap-3">
        <button className="btn btn-outline" onClick={() => downloadFile('/employees-import/template/', 'employees_template.xlsx').catch(toastErr)}><Download size={16} />تحميل النموذج</button>
        <div><label className="label">ملف Excel (اسم/رقم/قسم/فرع/شيفت/راتب)</label>
          <input type="file" accept=".xlsx" className="input" onChange={(e) => { setFile(e.target.files?.[0] || null); setPreview(null); }} /></div>
        <button className="btn btn-primary" disabled={busy || !file} onClick={doPreview}><Upload size={16} />معاينة</button>
      </div>
      {preview && <>
        <div className="grid grid-cols-3 gap-3">
          <Stat label="إجمالي الصفوف" value={preview.rows.length} />
          <Stat label="صالحة" value={preview.valid} tone="green" />
          <Stat label="بها أخطاء" value={preview.invalid} tone="red" />
        </div>
        <div className="card overflow-x-auto">
          <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>#</Th><Th>الاسم</Th><Th>رقم البصمة</Th><Th>القسم</Th><Th>الفرع</Th><Th>الشيفت</Th><Th>الراتب</Th><Th>الأخطاء</Th></tr></thead>
            <tbody>{preview.rows.length ? preview.rows.map((r) => (
              <tr key={r.row} className={r.ok ? 'border-t' : 'border-t bg-red-50'}><td className="p-2">{r.row}</td><td className="p-2">{r.name_ar}</td>
                <td className="p-2">{r.device_user_id ?? '—'}</td><td className="p-2">{r.department}</td><td className="p-2">{r.branch}</td><td className="p-2">{r.shift}</td>
                <td className="p-2">{r.monthly_salary}</td><td className="p-2 text-red-700">{r.errors.join('، ') || <CheckCircle2 size={16} className="text-green-600" />}</td></tr>
            )) : <Empty cols={8} />}</tbody></table>
        </div>
        <div className="flex justify-end"><button className="btn btn-primary" disabled={busy || !preview.valid} onClick={commit}>تأكيد استيراد {preview.valid} موظف</button></div>
      </>}
      {result && (
        <div className="card space-y-3">
          <h3 className="font-bold text-brand-900">نتيجة الاستيراد: نجح {result.created} / فشل {result.failed}</h3>
          {result.failed_rows.length > 0 && <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>الصف</Th><Th>الاسم</Th><Th>سبب الفشل</Th></tr></thead>
            <tbody>{result.failed_rows.map((r) => <tr key={r.row} className="border-t"><td className="p-2">{r.row}</td><td className="p-2">{r.name}</td><td className="p-2 text-red-700">{r.errors.join('، ')}</td></tr>)}</tbody></table>}
          {result.created_rows.length > 0 && <div className="text-sm text-slate-600">تم إنشاء: {result.created_rows.map((r) => `${r.name} (${r.code})`).join('، ')}</div>}
        </div>)}
    </div>
  );
}
