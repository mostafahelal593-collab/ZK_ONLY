import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Users, UserCheck, AlarmClock, UserX, LogOut, Wifi, RefreshCw } from 'lucide-react';
import KPICard from '@/components/common/KPICard';
import SearchFilter, { Filters } from '@/components/common/SearchFilter';
import AttendanceChart from '@/components/charts/AttendanceChart';
import BranchComparisonChart, { BranchRow } from '@/components/charts/BranchComparisonChart';
import AttendanceTable from '@/components/attendance/AttendanceTable';
import { useDevicesQuery, useEmployeesQuery, useTransactionsQuery, type Any } from '@/store/api';
import { fmtDateTime, today } from '@/utils/dateUtils';

const POLL = 5 * 60 * 1000; // تحديث تلقائي كل 5 دقائق

export default function DashboardPage() {
  const { t } = useTranslation();
  const [f, setF] = useState<Filters>({ date_from: today(), date_to: today() });
  const scope = { branch: f.branch, department: f.department };
  const txParams = { ...scope, employee__branch: f.branch, employee__department: f.department, from: f.date_from, to: f.date_to, page_size: 1000, ordering: '-check_in_time' };

  const emps = useEmployeesQuery({ ...scope, employment_status: 'active', page_size: 1 }, { pollingInterval: POLL });
  const tx = useTransactionsQuery(txParams, { pollingInterval: POLL });
  const devices = useDevicesQuery(undefined, { pollingInterval: POLL });

  const rows: Any[] = tx.data?.results || [];
  const devs: Any[] = devices.data?.results || [];

  const stats = useMemo(() => {
    const c = (s: string) => rows.filter((r) => r.status === s).length;
    const byShift: Record<string, { name: string; value: number; color?: string }> = {};
    const byBranch: Record<string, BranchRow> = {};
    rows.forEach((r) => {
      if (['present', 'late', 'early_departure', 'missing_checkout'].includes(r.status)) {
        const k = r.shift_name || t('common.noData');
        byShift[k] = byShift[k] || { name: k, value: 0, color: r.shift_color };
        byShift[k].value += 1;
      }
      const b = r.branch_name || r.employee_branch || '—';
      byBranch[b] = byBranch[b] || { name: b, present: 0, late: 0, absent: 0 };
      if (r.status === 'present') byBranch[b].present += 1;
      else if (r.status === 'late') byBranch[b].late += 1;
      else if (r.status === 'absent') byBranch[b].absent += 1;
    });
    return {
      present: c('present') + c('late') + c('early_departure') + c('missing_checkout'),
      late: c('late'), absent: c('absent'), missing: c('missing_checkout'),
      byShift: Object.values(byShift), byBranch: Object.values(byBranch),
    };
  }, [rows, t]);

  const refresh = () => { emps.refetch(); tx.refetch(); devices.refetch(); };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold text-brand-900">{t('nav.dashboard')}</h1>
        <button className="btn-outline" onClick={refresh}><RefreshCw size={16} className={tx.isFetching ? 'animate-spin' : ''} />{t('common.refresh')}</button>
      </div>
      <SearchFilter value={f} onChange={setF} showSearch={false} showDates />

      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4">
        <KPICard title={t('kpi.total')} value={emps.data?.count ?? '…'} icon={Users} />
        <KPICard title={t('kpi.present')} value={stats.present} icon={UserCheck} color="from-emerald-500 to-green-600" />
        <KPICard title={t('kpi.late')} value={stats.late} icon={AlarmClock} color="from-amber-400 to-yellow-500" />
        <KPICard title={t('kpi.absent')} value={stats.absent} icon={UserX} color="from-rose-500 to-red-600" />
        <KPICard title={t('kpi.missing')} value={stats.missing} icon={LogOut} color="from-fuchsia-500 to-purple-600" />
        <KPICard title={t('kpi.devices')} value={`${devs.filter((d) => d.is_online).length} / ${devs.length}`} icon={Wifi} color="from-sky-500 to-blue-600" />
      </div>

      <div className="grid lg:grid-cols-2 gap-4">
        <div className="card"><h3 className="font-bold mb-2">{t('att.byShift')}</h3><AttendanceChart data={stats.byShift} /></div>
        <div className="card"><h3 className="font-bold mb-2">{t('att.byBranch')}</h3><BranchComparisonChart data={stats.byBranch} /></div>
      </div>

      <div className="grid xl:grid-cols-3 gap-4">
        <div className="xl:col-span-2 space-y-2">
          <h3 className="font-bold">{t('att.recent')}</h3>
          <AttendanceTable data={rows.slice(0, 10)} loading={tx.isLoading} compact />
        </div>
        <div className="card">
          <h3 className="font-bold mb-3">{t('nav.devices')}</h3>
          <ul className="space-y-2">
            {devs.length === 0 && <li className="text-slate-400 text-sm">{t('common.noData')}</li>}
            {devs.map((d) => (
              <li key={d.id} className="flex items-center justify-between text-sm border-b border-slate-100 pb-2">
                <span className="flex items-center gap-2">
                  <span className={`h-2.5 w-2.5 rounded-full ${d.is_online ? 'bg-green-500 animate-pulse' : 'bg-red-500'}`} />
                  {d.name}
                </span>
                <span className="text-xs text-slate-400">{fmtDateTime(d.last_sync_at)}</span>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
