import { useCallback, useEffect, useRef, useState } from 'react';
import toast from 'react-hot-toast';
import clsx from 'clsx';
import {
  Database, UploadCloud, Building2, Users, Fingerprint, Server, ListChecks, Play, CheckCircle2, XCircle, RotateCcw, FileArchive,
} from 'lucide-react';
import { useBranchesQuery, type Any } from '@/store/api';
import {
  getImportJob, getImportStatus, listImportJobs, previewImport, startImport, uploadZkFile,
  type Counters, type ImportJob, type ImportOptions, type ImportPreview,
} from '@/api/imports';
import { fmtDateTime } from '@/utils/dateUtils';

const ACCEPT = ['.mdb', '.accdb', '.rar', '.zip'];
const nf = (n?: number | null) => (n ?? 0).toLocaleString('en-US');
const fmtSize = (b: number) => (b > 1024 * 1024 ? `${(b / 1024 / 1024).toFixed(1)} MB` : `${Math.ceil(b / 1024)} KB`);

const ENTITY_LABELS: Record<string, string> = {
  branch: 'الفرع', departments: 'الأقسام', positions: 'الوظائف', employees: 'الموظفون',
  templates: 'قوالب البصمات', devices: 'الأجهزة', logs: 'سجلات الحضور',
};
const STEP_LABELS: Record<string, string> = {
  'الفرع': 'جارٍ تجهيز الفرع...', 'الأقسام': 'جارٍ استيراد الأقسام...', 'الوظائف': 'جارٍ استيراد الوظائف...',
  'الموظفون': 'جارٍ استيراد الموظفين...', 'قوالب البصمات': 'جارٍ استيراد قوالب البصمات...', 'الأجهزة': 'جارٍ استيراد الأجهزة...',
};
const STATUS_BADGE: Record<string, string> = {
  completed: 'bg-green-100 text-green-700', failed: 'bg-red-100 text-red-700', running: 'bg-blue-100 text-blue-700',
  ready: 'bg-sky-100 text-sky-700', pending: 'bg-slate-100 text-slate-600', previewing: 'bg-amber-100 text-amber-700',
};

/** يحول عدادات المحرك إلى أعمدة: جديد / محدث / متجاهل */
function summarize(entity: string, c: Record<string, number>) {
  const created = (c.created || 0) + (c.created_placeholder || 0) + (c.created_from_logs || 0);
  const updated = c.updated || 0;
  const skipped = entity === 'logs'
    ? (c.already_existing || 0) + (c.skipped_unknown_user || 0) + (c.skipped_bad_time || 0) + (c.skipped_out_of_range || 0)
    : (c.unchanged || 0) + (c.existing || 0) + (c.skipped || 0);
  return { created, updated, skipped };
}

function stepText(job: ImportJob) {
  if (job.current_step.startsWith('سجلات البصمة')) return `جارٍ استيراد سجلات الحضور... ${job.current_step.replace('سجلات البصمة', '').trim()}`;
  return STEP_LABELS[job.current_step] || job.current_step || 'في قائمة الانتظار...';
}

function ProgressBar({ value, className }: { value: number; className?: string }) {
  return (
    <div className={clsx('w-full h-3 rounded-full bg-slate-200 overflow-hidden', className)}>
      <div className="h-full rounded-full bg-brand-gradient transition-all duration-500" style={{ width: `${Math.min(100, Math.max(0, value))}%` }} />
    </div>
  );
}

function CountCard({ icon: Icon, label, value }: { icon: typeof Users; label: string; value: number }) {
  return (
    <div className="rounded-xl border border-slate-200 bg-[#F5F7FA] p-4 flex items-center gap-3">
      <div className="p-2.5 rounded-xl bg-white text-[#0078D7] shadow-sm"><Icon size={22} /></div>
      <div>
        <div className="text-xs text-slate-500">{label}</div>
        <div className="text-xl font-extrabold text-[#0A1F5C]" dir="ltr">{nf(value)}</div>
      </div>
    </div>
  );
}

function ResultTable({ counters }: { counters: Counters }) {
  const rows = Object.keys(ENTITY_LABELS).filter((k) => counters[k]);
  if (!rows.length) return null;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="bg-[#0A1F5C] text-white">
          <tr><th className="p-2 text-start">العنصر</th><th className="p-2 text-start">جديد</th><th className="p-2 text-start">محدّث</th><th className="p-2 text-start">موجود مسبقاً / متجاهل</th></tr>
        </thead>
        <tbody>
          {rows.map((k) => {
            const s = summarize(k, counters[k]);
            return (
              <tr key={k} className="border-t">
                <td className="p-2 font-semibold">{ENTITY_LABELS[k]}</td>
                <td className="p-2 text-green-700 font-bold" dir="ltr">{nf(s.created)}</td>
                <td className="p-2 text-[#0078D7]" dir="ltr">{nf(s.updated)}</td>
                <td className="p-2 text-slate-500" dir="ltr">{nf(s.skipped)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
      {counters.logs && (
        <p className="text-xs text-slate-500 mt-2">
          سجلات الحضور: تمت قراءة {nf(counters.logs.read)} سجل — {nf(counters.logs.already_existing)} موجود مسبقاً،
          {' '}{nf(counters.logs.skipped_unknown_user)} لموظف غير موجود في الملف{counters.logs.skipped_out_of_range ? `، ${nf(counters.logs.skipped_out_of_range)} خارج الفترة المحددة` : ''}.
        </p>
      )}
    </div>
  );
}

export default function ZkImportPage() {
  const { data: branchesData } = useBranchesQuery();
  const branches: Any[] = branchesData?.results || [];
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const [uploadPct, setUploadPct] = useState<number | null>(null);
  const [job, setJob] = useState<ImportJob | null>(null);
  const [history, setHistory] = useState<ImportJob[]>([]);
  const [starting, setStarting] = useState(false);
  const [opts, setOpts] = useState<ImportOptions>({
    branch_id: null, import_logs: true, import_templates: true, import_positions: true, import_devices: true,
    update_existing: true, date_from: null, date_to: null,
  });
  const inputRef = useRef<HTMLInputElement>(null);
  const preview = (job?.preview && 'summary' in job.preview ? job.preview : null) as ImportPreview | null;
  const running = job?.status === 'running';

  const loadHistory = useCallback(() => { listImportJobs().then(setHistory).catch(() => undefined); }, []);
  useEffect(() => { loadHistory(); }, [loadHistory]);

  // استطلاع الحالة كل ثانيتين أثناء التشغيل
  useEffect(() => {
    if (!job || job.status !== 'running') return undefined;
    const t = setInterval(async () => {
      try {
        const s = await getImportStatus(job.id);
        if (s.status === 'completed' || s.status === 'failed') {
          const full = await getImportJob(job.id);
          setJob(full);
          loadHistory();
          if (full.status === 'completed') toast.success('اكتمل الاستيراد بنجاح'); else toast.error('فشل الاستيراد');
        } else setJob((j) => (j ? { ...j, ...s } : j));
      } catch { /* محاولة أخرى في الدورة التالية */ }
    }, 2000);
    return () => clearInterval(t);
  }, [job?.id, job?.status, loadHistory]); // eslint-disable-line react-hooks/exhaustive-deps

  const pick = (f?: File | null) => {
    if (!f) return;
    const ext = f.name.slice(f.name.lastIndexOf('.')).toLowerCase();
    if (!ACCEPT.includes(ext)) { toast.error(`امتداد غير مدعوم. المسموح: ${ACCEPT.join(' ، ')}`); return; }
    setFile(f); setJob(null); setUploadPct(null);
  };

  const doUpload = async () => {
    if (!file) return;
    setUploadPct(0);
    try {
      const j = await uploadZkFile(file, setUploadPct);
      setJob(j.preview && 'summary' in j.preview ? j : await previewImport(j.id));
      if (j.status === 'failed') toast.error(j.errors?.[0]?.message || 'الملف غير صالح');
      else toast.success('تم رفع الملف وقراءته');
      loadHistory();
    } catch (e) { toast.error((e as Error).message); setUploadPct(null); }
  };

  const doStart = async () => {
    if (!job) return;
    setStarting(true);
    try {
      const j = await startImport(job.id, opts);
      setJob(j);
      if (j.status === 'completed') { toast.success('اكتمل الاستيراد بنجاح'); loadHistory(); }
    } catch (e) { toast.error((e as Error).message); } finally { setStarting(false); }
  };

  const reset = () => { setFile(null); setJob(null); setUploadPct(null); if (inputRef.current) inputRef.current.value = ''; };

  return (
    <div className="space-y-5">
      <div className="flex items-center gap-3">
        <div className="p-3 rounded-2xl bg-brand-gradient text-white"><Database /></div>
        <div>
          <h1 className="text-2xl font-extrabold text-[#0A1F5C]">استيراد قاعدة بيانات بصمة ZK</h1>
          <p className="text-sm text-slate-500">نقل الأقسام والموظفين والبصمات والأجهزة وسجلات الحضور من برنامج ZKTime / Att2000 (ملف att2000.mdb) — إعادة الاستيراد لا تكرر أي بيانات.</p>
        </div>
      </div>

      {/* الخطوة 1: الملف */}
      <div className="card space-y-4">
        <h3 className="font-bold text-[#0A1F5C]">١. اختيار الملف</h3>
        <div
          onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => { e.preventDefault(); setDragOver(false); pick(e.dataTransfer.files?.[0]); }}
          onClick={() => !running && inputRef.current?.click()}
          className={clsx('border-2 border-dashed rounded-2xl p-8 text-center cursor-pointer transition',
            dragOver ? 'border-[#00AEEF] bg-sky-50' : 'border-slate-300 bg-[#F5F7FA] hover:border-[#0078D7]')}
        >
          <UploadCloud className="mx-auto text-[#0078D7]" size={42} />
          <p className="mt-2 font-semibold text-[#0A1F5C]">اسحب الملف هنا أو اضغط للاختيار</p>
          <p className="text-xs text-slate-500 mt-1">الصيغ المقبولة: .mdb ، .accdb ، .rar ، .zip — حتى 1GB</p>
          <input ref={inputRef} type="file" accept={ACCEPT.join(',')} className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
        </div>
        {file && (
          <div className="flex flex-wrap items-center gap-3 justify-between">
            <div className="flex items-center gap-2 text-sm"><FileArchive size={18} className="text-[#0078D7]" /><span className="font-semibold" dir="ltr">{file.name}</span><span className="text-slate-500">({fmtSize(file.size)})</span></div>
            <div className="flex gap-2">
              {!job && <button className="btn-primary" onClick={doUpload} disabled={uploadPct !== null}><UploadCloud size={16} />رفع وقراءة الملف</button>}
              <button className="btn-outline" onClick={reset} disabled={running}><RotateCcw size={16} />ملف آخر</button>
            </div>
          </div>
        )}
        {uploadPct !== null && !job && (
          <div className="space-y-1">
            <ProgressBar value={uploadPct} />
            <p className="text-xs text-slate-500">{uploadPct < 100 ? `جارٍ رفع الملف... ${uploadPct}%` : 'تم الرفع — جارٍ فك الضغط وقراءة الجداول...'}</p>
          </div>
        )}
      </div>

      {/* الخطوة 2: المعاينة والخيارات */}
      {job && preview && (
        <div className="card space-y-4">
          <h3 className="font-bold text-[#0A1F5C]">٢. محتوى الملف</h3>
          {!preview.is_valid && <div className="rounded-xl bg-red-50 text-red-700 p-3 text-sm">الملف لا يحتوي على الجداول المطلوبة: {preview.missing_tables.join('، ')}</div>}
          <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-5 gap-3">
            <CountCard icon={Building2} label="عدد الأقسام" value={preview.summary.departments} />
            <CountCard icon={Users} label="عدد الموظفين" value={preview.summary.users} />
            <CountCard icon={Fingerprint} label="عدد البصمات" value={preview.summary.templates} />
            <CountCard icon={Server} label="عدد الأجهزة" value={preview.summary.devices} />
            <CountCard icon={ListChecks} label="عدد سجلات الحضور" value={preview.summary.logs} />
          </div>
          {preview.machines.length > 0 && (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead className="bg-slate-50"><tr><th className="p-2 text-start">الجهاز</th><th className="p-2 text-start">IP</th><th className="p-2 text-start">المنفذ</th><th className="p-2 text-start">الرقم التسلسلي</th><th className="p-2 text-start">كلمة مرور الاتصال</th></tr></thead>
                <tbody>
                  {preview.machines.map((m) => (
                    <tr key={m.serial || m.ip} className="border-t">
                      <td className="p-2">{m.name}</td><td className="p-2" dir="ltr">{m.ip}</td><td className="p-2" dir="ltr">{m.port}</td>
                      <td className="p-2" dir="ltr">{m.serial}</td><td className="p-2">{m.has_password ? 'محددة (ستُحفظ ولن تُعرض)' : 'لا يوجد'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {preview.is_valid && job.status !== 'completed' && (
            <>
              <h3 className="font-bold text-[#0A1F5C] pt-2">٣. خيارات الاستيراد</h3>
              <div className="grid md:grid-cols-3 gap-4">
                <div>
                  <label className="label">الفرع</label>
                  <select className="input" value={opts.branch_id ?? ''} disabled={running}
                    onChange={(e) => setOpts({ ...opts, branch_id: e.target.value ? Number(e.target.value) : null })}>
                    <option value="">الفرع الرئيسي (يُنشأ تلقائياً إن لم يوجد)</option>
                    {branches.map((b) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}
                  </select>
                </div>
                <div>
                  <label className="label">سجلات الحضور من تاريخ</label>
                  <input type="date" className="input" value={opts.date_from ?? ''} disabled={running || !opts.import_logs}
                    onChange={(e) => setOpts({ ...opts, date_from: e.target.value || null })} />
                </div>
                <div>
                  <label className="label">إلى تاريخ</label>
                  <input type="date" className="input" value={opts.date_to ?? ''} disabled={running || !opts.import_logs}
                    onChange={(e) => setOpts({ ...opts, date_to: e.target.value || null })} />
                </div>
              </div>
              <div className="flex flex-wrap gap-6 text-sm">
                {([['import_logs', 'استيراد سجلات الحضور'], ['import_templates', 'استيراد قوالب البصمات'], ['import_devices', 'استيراد الأجهزة'],
                  ['update_existing', 'تحديث بيانات الموظفين الموجودين']] as [keyof ImportOptions, string][]).map(([k, l]) => (
                  <label key={k} className="flex items-center gap-2 cursor-pointer">
                    <input type="checkbox" className="w-4 h-4 accent-[#0078D7]" checked={Boolean(opts[k])} disabled={running}
                      onChange={(e) => setOpts({ ...opts, [k]: e.target.checked })} />{l}
                  </label>
                ))}
              </div>
              {!running && (
                <button className="btn-primary" onClick={doStart} disabled={starting}><Play size={16} />{starting ? 'جارٍ البدء...' : 'بدء الاستيراد'}</button>
              )}
            </>
          )}
        </div>
      )}

      {/* التقدم والنتيجة */}
      {job && (job.status === 'running' || job.status === 'completed' || (job.status === 'failed' && job.started_at)) && (
        <div className="card space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-bold text-[#0A1F5C]">{running ? 'جارٍ الاستيراد' : 'نتيجة الاستيراد'}</h3>
            {job.status === 'completed' && <span className="flex items-center gap-1 text-green-700 font-bold"><CheckCircle2 size={18} />مكتمل{job.duration_seconds != null ? ` خلال ${job.duration_seconds} ثانية` : ''}</span>}
            {job.status === 'failed' && <span className="flex items-center gap-1 text-red-700 font-bold"><XCircle size={18} />فشل</span>}
          </div>
          {running && (
            <div className="space-y-1">
              <ProgressBar value={job.progress} />
              <div className="flex justify-between text-sm"><span className="text-[#0078D7] font-semibold">{stepText(job)}</span><span dir="ltr">{job.progress}%</span></div>
            </div>
          )}
          <ResultTable counters={job.counters || {}} />
          {job.errors?.length > 0 && (
            <div>
              <h4 className="font-bold text-red-700 mb-2">الأخطاء والتنبيهات ({nf(job.error_count ?? job.errors.length)})</h4>
              <ul className="max-h-60 overflow-y-auto text-sm space-y-1 bg-red-50 rounded-xl p-3">
                {job.errors.map((e, i) => <li key={i} className="text-red-800">[{ENTITY_LABELS[e.step] || e.step}{e.row ? ` — صف ${e.row}` : ''}] {e.message}</li>)}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* السجل */}
      <div className="card">
        <h3 className="font-bold text-[#0A1F5C] mb-3">سجل عمليات الاستيراد</h3>
        {history.length === 0 ? <p className="text-sm text-slate-400">لا توجد عمليات سابقة</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50">
                <tr><th className="p-2 text-start">#</th><th className="p-2 text-start">التاريخ</th><th className="p-2 text-start">المستخدم</th><th className="p-2 text-start">الملف</th><th className="p-2 text-start">الحالة</th><th className="p-2 text-start">موظفون جدد</th><th className="p-2 text-start">سجلات جديدة</th><th className="p-2 text-start">المدة</th></tr>
              </thead>
              <tbody>
                {history.map((h) => (
                  <tr key={h.id} className="border-t hover:bg-slate-50 cursor-pointer" onClick={() => getImportJob(h.id).then(setJob)}>
                    <td className="p-2" dir="ltr">{h.id}</td>
                    <td className="p-2">{fmtDateTime(h.created_at)}</td>
                    <td className="p-2">{h.created_by_name || 'سطر الأوامر'}</td>
                    <td className="p-2" dir="ltr">{h.original_name}</td>
                    <td className="p-2"><span className={clsx('badge', STATUS_BADGE[h.status])}>{h.status_display}</span></td>
                    <td className="p-2" dir="ltr">{nf(h.counters?.employees?.created)}</td>
                    <td className="p-2" dir="ltr">{nf(h.counters?.logs?.created)}</td>
                    <td className="p-2" dir="ltr">{h.duration_seconds != null ? `${h.duration_seconds}s` : '—'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
