import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import { Link } from 'react-router-dom';
import { RefreshCw, PlugZap, Fingerprint, Plus, Download, UserPlus, X, HardDriveDownload, ListChecks } from 'lucide-react';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import {
  useBranchesQuery, useDevicesQuery, usePullLogsMutation, usePullUsersMutation, useSaveDeviceMutation, useSyncAllMutation,
  useSyncLogsQuery, useTestDeviceMutation, type Any,
} from '@/store/api';
import { fmtDateTime } from '@/utils/dateUtils';
import { apiError } from '@/utils/formatters';

const EMPTY = { ip_address: '', port: 4370, name: '', password: '', serial_number: '', branch: '', location: '' };

function AddDeviceModal({ onClose }: { onClose: () => void }) {
  const [form, setForm] = useState({ ...EMPTY });
  const [save, { isLoading }] = useSaveDeviceMutation();
  const { data: br } = useBranchesQuery();
  const set = (k: keyof typeof EMPTY, v: string | number) => setForm((f) => ({ ...f, [k]: v }));
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!/^(\d{1,3}\.){3}\d{1,3}$/.test(form.ip_address.trim())) { toast.error('أدخل عنوان IP صحيح مثل 10.0.0.40'); return; }
    const body: Any = { ip_address: form.ip_address.trim(), port: Number(form.port) || 4370, protocol: 'tcp_ip', name: form.name.trim(),
      serial_number: form.serial_number.trim(), location: form.location.trim() };
    if (form.password.trim()) body.password = form.password.trim();
    if (form.branch) body.branch = Number(form.branch);
    try { await save({ body }).unwrap(); toast.success('تمت إضافة الجهاز — اضغط "اختبار الاتصال" للتأكد'); onClose(); } catch (err) { toast.error(apiError(err)); }
  };
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-center justify-center p-4" onClick={onClose}>
      <form className="card w-full max-w-lg space-y-3" onClick={(e) => e.stopPropagation()} onSubmit={submit}>
        <div className="flex justify-between items-center">
          <h3 className="font-bold text-lg text-brand-900">إضافة جهاز بصمة بالـ IP</h3>
          <button type="button" onClick={onClose} aria-label="close"><X size={20} /></button>
        </div>
        <div className="grid grid-cols-3 gap-3">
          <div className="col-span-2"><label className="label">عنوان IP *</label><input className="input" dir="ltr" placeholder="10.0.0.40" required value={form.ip_address} onChange={(e) => set('ip_address', e.target.value)} /></div>
          <div><label className="label">المنفذ</label><input className="input" dir="ltr" type="number" value={form.port} onChange={(e) => set('port', e.target.value)} /></div>
        </div>
        <div><label className="label">اسم الجهاز</label><input className="input" placeholder="مثال: جهاز الاستقبال" value={form.name} onChange={(e) => set('name', e.target.value)} /></div>
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">كلمة مرور الاتصال (اختياري)</label><input className="input" dir="ltr" type="password" autoComplete="new-password" value={form.password} onChange={(e) => set('password', e.target.value)} /></div>
          <div><label className="label">الرقم التسلسلي (اختياري)</label><input className="input" dir="ltr" value={form.serial_number} onChange={(e) => set('serial_number', e.target.value)} /></div>
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div><label className="label">الفرع</label>
            <select className="input" value={form.branch} onChange={(e) => set('branch', e.target.value)}>
              <option value="">—</option>{(br?.results || []).map((b: Any) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}
            </select></div>
          <div><label className="label">الموقع</label><input className="input" value={form.location} onChange={(e) => set('location', e.target.value)} /></div>
        </div>
        <div className="flex gap-2 justify-end pt-2">
          <button type="button" className="btn-outline" onClick={onClose}>إلغاء</button>
          <button className="btn-primary" disabled={isLoading}><Plus size={16} />إضافة الجهاز</button>
        </div>
      </form>
    </div>
  );
}

export default function DevicesPage() {
  const { t } = useTranslation();
  const { data, isLoading } = useDevicesQuery(undefined, { pollingInterval: 60000 });
  const { data: logs } = useSyncLogsQuery({ page_size: 50, ordering: '-sync_start' });
  const [pullLogs, { isLoading: syncing, originalArgs: syncingArgs }] = usePullLogsMutation();
  const [pullUsers, { isLoading: pullingUsers, originalArgs: pullingId }] = usePullUsersMutation();
  const [showAdd, setShowAdd] = useState(false);
  const syncingId = syncingArgs?.id;
  const [test, { isLoading: testing }] = useTestDeviceMutation();
  const [syncAll, { isLoading: syncingAll }] = useSyncAllMutation();
  const devices: Any[] = data?.results || [];
  const allLogs: Any[] = logs?.results || [];
  const errors = allLogs.filter((l) => l.status !== 'success');

  const doSync = async (id: number, full = false) => {
    if (full && !confirm('قراءة كاملة لكل السجلات المخزنة على الجهاز؟ قد تستغرق عدة دقائق — السجلات الموجودة لن تتكرر.')) return;
    try {
      const r = await pullLogs({ id, full }).unwrap();
      toast.success(`${full ? 'قراءة كاملة' : 'قراءة الجديد'}: ${r?.records_fetched ?? 0} سجل — جديد ${r?.records_new ?? 0}، مكرر ${r?.records_duplicate ?? 0}، `
        + `مربوط ${r?.records_matched ?? 0}، معلّق ${r?.records_unmatched ?? 0}، فاشل ${r?.records_failed ?? 0}`, { duration: 8000 });
    }
    catch (e) { toast.error((e as Any)?.data?.error_message || apiError(e)); }
  };
  const doUsers = async (id: number) => {
    try { const r = await pullUsers(id).unwrap(); toast.success(`على الجهاز ${r.users_on_device} مستخدم — أُنشئ ${r.employees_created} موظف جديد`); }
    catch (e) { toast.error(apiError(e)); }
  };
  const doTest = async (id: number) => {
    try { const r = await test(id).unwrap(); r?.connected === false ? toast.error(r?.detail || t("status.offline")) : toast.success(t('status.online')); } catch (e) { toast.error(apiError(e)); }
  };
  const doAll = async () => { try { await syncAll().unwrap(); toast.success(t('common.saved')); } catch (e) { toast.error(apiError(e)); } };
  const lastCount = (d: Any) => (d.raw_logs_count ?? allLogs.find((l) => l.device === d.id)?.records_fetched ?? '—');

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-extrabold text-brand-900">{t('nav.devices')}</h1>
        <div className="flex gap-2">
          <Link to="/devices/reconciliation" className="btn-outline"><ListChecks size={16} />مطابقة السجلات</Link>
          <button className="btn-outline" onClick={() => setShowAdd(true)}><Plus size={16} />إضافة جهاز</button>
          <button className="btn-primary" onClick={doAll} disabled={syncingAll}><RefreshCw size={16} className={syncingAll ? 'animate-spin' : ''} />{t('dev.syncAll')}</button>
        </div>
      </div>
      {showAdd && <AddDeviceModal onClose={() => setShowAdd(false)} />}
      {isLoading ? <LoadingSpinner /> : devices.length === 0 ? <div className="card text-center text-slate-400 py-10">{t('common.noData')}</div> : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {devices.map((d) => (
            <div key={d.id} className="card space-y-3">
              <div className="flex justify-between items-start">
                <div className="flex items-center gap-3">
                  <div className="p-2.5 rounded-xl bg-brand-50 text-brand-700"><Fingerprint /></div>
                  <div>
                    <div className="font-bold">{d.name}</div>
                    <div className="text-xs text-slate-500" dir="ltr">{d.ip_address}:{d.port} • {d.serial_number}</div>
                  </div>
                </div>
                <span className={`badge ${d.is_online ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'}`}>{d.is_online ? '🟢' : '🔴'} {t(d.is_online ? 'status.online' : 'status.offline')}</span>
              </div>
              {d.is_simulation && <span className="badge bg-amber-100 text-amber-800">{t('dev.simulated')}</span>}
              <div className="grid grid-cols-2 text-sm gap-2">
                <div><div className="text-slate-500 text-xs">{t('dev.lastSync')}</div>{fmtDateTime(d.last_sync_at)}</div>
                <div><div className="text-slate-500 text-xs">{t('dev.records')}</div>{typeof lastCount(d) === 'number' ? lastCount(d).toLocaleString('en-US') : lastCount(d)}</div>
                <div><div className="text-slate-500 text-xs">{t('common.branch')}</div>{d.branch_name || '—'}</div>
                <div><div className="text-slate-500 text-xs">الموقع</div>{d.location || '—'}</div>
                <div className="col-span-2"><div className="text-slate-500 text-xs">ضبط ساعة الجهاز</div>
                  {d.auto_sync_clock === false ? 'متوقف' : d.last_clock_sync_at ? `${fmtDateTime(d.last_clock_sync_at)}${d.last_clock_drift_seconds != null ? ` (كان الفرق ${Math.round(d.last_clock_drift_seconds)} ث)` : ''}` : 'عند أول اتصال'}</div>
              </div>
              <div className="grid grid-cols-2 gap-2">
                <button className="btn-primary justify-center text-xs" disabled={syncing} onClick={() => doSync(d.id)} title="يقرأ السجلات من آخر مزامنة">
                  {syncing && syncingId === d.id && !syncingArgs?.full ? <RefreshCw size={14} className="animate-spin" /> : <Download size={14} />}قراءة الجديد
                </button>
                <button className="btn-outline justify-center text-xs" disabled={syncing} onClick={() => doSync(d.id, true)} title="يقرأ كل السجلات المخزنة على الجهاز">
                  {syncing && syncingId === d.id && syncingArgs?.full ? <RefreshCw size={14} className="animate-spin" /> : <HardDriveDownload size={14} />}قراءة كاملة
                </button>
                <button className="btn-outline justify-center text-xs" disabled={testing} onClick={() => doTest(d.id)}><PlugZap size={14} />اختبار الاتصال</button>
                <button className="btn-outline justify-center text-xs" disabled={pullingUsers} onClick={() => doUsers(d.id)}>
                  <UserPlus size={14} className={pullingUsers && pullingId === d.id ? 'animate-pulse' : ''} />سحب المستخدمين
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
      <div className="card">
        <h3 className="font-bold mb-3">{t('dev.errors')}</h3>
        {errors.length === 0 ? <p className="text-sm text-slate-400">{t('common.noData')}</p> : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead className="bg-slate-50"><tr><th className="p-2 text-start">{t('dev.name')}</th><th className="p-2 text-start">{t('common.date')}</th><th className="p-2 text-start">{t('emp.status')}</th><th className="p-2 text-start">الخطأ</th></tr></thead>
              <tbody>
                {errors.map((l) => (
                  <tr key={l.id} className="border-t">
                    <td className="p-2">{l.device_name || l.device}</td><td className="p-2">{fmtDateTime(l.sync_start)}</td>
                    <td className="p-2"><span className="badge bg-red-100 text-red-700">{l.status}</span></td>
                    <td className="p-2 text-red-700 max-w-md truncate" title={l.error_message}>{l.error_message}</td>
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
