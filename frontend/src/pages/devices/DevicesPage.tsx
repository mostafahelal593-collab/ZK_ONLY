import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import { RefreshCw, PlugZap, Fingerprint } from 'lucide-react';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import { useDevicesQuery, useSyncAllMutation, useSyncDeviceMutation, useSyncLogsQuery, useTestDeviceMutation, type Any } from '@/store/api';
import { fmtDateTime } from '@/utils/dateUtils';
import { apiError } from '@/utils/formatters';

export default function DevicesPage() {
  const { t } = useTranslation();
  const { data, isLoading } = useDevicesQuery(undefined, { pollingInterval: 60000 });
  const { data: logs } = useSyncLogsQuery({ page_size: 50, ordering: '-sync_start' });
  const [sync, { isLoading: syncing, originalArgs: syncingId }] = useSyncDeviceMutation();
  const [test, { isLoading: testing }] = useTestDeviceMutation();
  const [syncAll, { isLoading: syncingAll }] = useSyncAllMutation();
  const devices: Any[] = data?.results || [];
  const allLogs: Any[] = logs?.results || [];
  const errors = allLogs.filter((l) => l.status !== 'success');

  const doSync = async (id: number) => {
    try { const r = await sync(id).unwrap(); toast.success(`${t('dev.sync')}: ${r?.records_new ?? r?.new ?? ''} ✓`); } catch (e) { toast.error(apiError(e)); }
  };
  const doTest = async (id: number) => {
    try { const r = await test(id).unwrap(); r?.connected === false ? toast.error(r?.detail || t("status.offline")) : toast.success(t('status.online')); } catch (e) { toast.error(apiError(e)); }
  };
  const doAll = async () => { try { await syncAll().unwrap(); toast.success(t('common.saved')); } catch (e) { toast.error(apiError(e)); } };
  const lastCount = (id: number) => allLogs.find((l) => l.device === id)?.records_fetched ?? '—';

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-extrabold text-brand-900">{t('nav.devices')}</h1>
        <button className="btn-primary" onClick={doAll} disabled={syncingAll}><RefreshCw size={16} className={syncingAll ? 'animate-spin' : ''} />{t('dev.syncAll')}</button>
      </div>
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
                <div><div className="text-slate-500 text-xs">{t('dev.records')}</div>{lastCount(d.id)}</div>
                <div><div className="text-slate-500 text-xs">{t('common.branch')}</div>{d.branch_name || '—'}</div>
                <div><div className="text-slate-500 text-xs">الموقع</div>{d.location || '—'}</div>
              </div>
              <div className="flex gap-2">
                <button className="btn-primary flex-1 justify-center" disabled={syncing} onClick={() => doSync(d.id)}>
                  <RefreshCw size={14} className={syncing && syncingId === d.id ? 'animate-spin' : ''} />{t('dev.sync')}
                </button>
                <button className="btn-outline" disabled={testing} onClick={() => doTest(d.id)}><PlugZap size={14} />{t('dev.test')}</button>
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
