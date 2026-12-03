import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { Pencil } from 'lucide-react';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import AttendanceTable from '@/components/attendance/AttendanceTable';
import ReviewModal from '@/components/attendance/ReviewModal';
import { useEmployeeHistoryQuery, useEmployeeQuery, useEmployeeSummaryQuery, useTransactionsQuery, type Any } from '@/store/api';
import { statusClass } from '@/utils/formatters';
import { daysAgo, today } from '@/utils/dateUtils';

export default function EmployeeDetailPage() {
  const { id } = useParams();
  const { t } = useTranslation();
  const { data: e, isLoading } = useEmployeeQuery(id!);
  const { data: summary } = useEmployeeSummaryQuery(id!);
  const { data: history } = useEmployeeHistoryQuery(id!);
  const { data: tx, isLoading: txl } = useTransactionsQuery({ employee: id, from: daysAgo(30), to: today(), page_size: 100 });
  const [sel, setSel] = useState<Any | null>(null);

  if (isLoading || !e) return <LoadingSpinner />;
  const info: [string, Any][] = [
    [t('emp.id'), e.employee_id], [t('common.branch'), e.branch_name], [t('common.department'), e.department_name],
    [t('emp.position'), e.position_name], [t('emp.phone'), e.phone], ['واتساب', e.whatsapp_number],
    ['رقم البصمة', e.device_user_id], ['تاريخ التعيين', e.joining_date],
  ];
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold text-brand-900">{e.name_ar} <span className={`badge ${statusClass(e.employment_status)}`}>{t(`status.${e.employment_status}`, { defaultValue: e.employment_status })}</span></h1>
        <Link to={`/employees/${id}/edit`} className="btn-outline"><Pencil size={16} />{t('common.edit')}</Link>
      </div>
      <div className="card grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
        {info.map(([k, v]) => <div key={k}><div className="text-slate-500">{k}</div><b>{v ?? '—'}</b></div>)}
      </div>
      {summary && (
        <div className="card grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
          {Object.entries(summary).filter(([, v]) => typeof v !== 'object').map(([k, v]) => (
            <div key={k}><div className="text-slate-500">{k}</div><b className="text-lg">{String(v)}</b></div>
          ))}
        </div>
      )}
      <h3 className="font-bold">{t('nav.attendance')} (30 يوم)</h3>
      <AttendanceTable data={tx?.results || []} loading={txl} onExplain={setSel} />
      {history && (
        <div className="card text-sm">
          <h3 className="font-bold mb-2">سجل النقل والحالة</h3>
          {[...(history.transfers || []), ...(history.status_history || [])].length === 0 && <p className="text-slate-400">{t('common.noData')}</p>}
          <ul className="space-y-1">
            {(history.transfers || []).map((h: Any) => <li key={`t${h.id}`}>🔁 {h.transfer_date}: {h.reason || 'نقل'}</li>)}
            {(history.status_history || []).map((h: Any) => <li key={`s${h.id}`}>⚙️ {h.changed_at || h.created_at}: {h.old_status} ← {h.new_status}</li>)}
          </ul>
        </div>
      )}
      <ReviewModal tx={sel} onClose={() => setSel(null)} readOnly />
    </div>
  );
}
