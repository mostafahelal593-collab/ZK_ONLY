import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import { Cpu } from 'lucide-react';
import SearchFilter, { Filters } from '@/components/common/SearchFilter';
import AttendanceTable from '@/components/attendance/AttendanceTable';
import ReviewModal from '@/components/attendance/ReviewModal';
import { useProcessAttendanceMutation, useTransactionsQuery, type Any } from '@/store/api';
import { daysAgo, today } from '@/utils/dateUtils';
import { apiError } from '@/utils/formatters';

const PAGE_SIZE = 25;

export default function AttendancePage() {
  const { t } = useTranslation();
  const [mode, setMode] = useState<'daily' | 'weekly'>('daily');
  const [f, setF] = useState<Filters>({ date_from: today(), date_to: today() });
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const [sel, setSel] = useState<Any | null>(null);
  const [processDay, { isLoading: processing }] = useProcessAttendanceMutation();
  const { data, isLoading, isFetching } = useTransactionsQuery({
    search: f.search, employee__branch: f.branch, employee__department: f.department,
    from: f.date_from, to: f.date_to, status, page, page_size: PAGE_SIZE, ordering: '-date',
  });

  const switchMode = (m: 'daily' | 'weekly') => {
    setMode(m); setPage(1);
    setF({ ...f, date_from: m === 'daily' ? today() : daysAgo(6), date_to: today() });
  };
  const runEngine = async () => {
    try { const r = await processDay({ date: f.date_to || today() }).unwrap(); toast.success(r?.detail || t('common.saved')); }
    catch (e) { toast.error(apiError(e)); }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 items-center justify-between">
        <h1 className="text-2xl font-extrabold text-brand-900">{t('nav.attendance')}</h1>
        <div className="flex gap-2">
          <div className="inline-flex rounded-lg border border-slate-300 overflow-hidden">
            {(['daily', 'weekly'] as const).map((m) => (
              <button key={m} onClick={() => switchMode(m)} className={`px-4 py-2 text-sm font-semibold ${mode === m ? 'bg-brand-700 text-white' : 'bg-white'}`}>{t(`att.${m}`)}</button>
            ))}
          </div>
          <button className="btn-primary" onClick={runEngine} disabled={processing}><Cpu size={16} />{t('att.process')}</button>
        </div>
      </div>
      <SearchFilter value={f} onChange={(v) => { setF(v); setPage(1); }} showDates>
        <select className="input" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">{t('emp.status')}: {t('common.all')}</option>
          {['present', 'late', 'absent', 'early_departure', 'missing_checkout', 'leave', 'holiday', 'day_off'].map((s) => (
            <option key={s} value={s}>{t(`status.${s}`, { defaultValue: s })}</option>
          ))}
        </select>
      </SearchFilter>
      <div className="flex gap-4 text-xs text-slate-500">
        <span>🟩 {t('status.present')}</span><span>🟨 {t('status.late')}</span><span>🟥 {t('status.absent')}</span>
        {isFetching && <span>{t('common.loading')}</span>}
      </div>
      <AttendanceTable data={data?.results || []} loading={isLoading} page={page} pageSize={PAGE_SIZE} total={data?.count || 0} onPageChange={setPage} onExplain={setSel} />
      <ReviewModal tx={sel} onClose={() => setSel(null)} readOnly={!sel?.requires_review} />
    </div>
  );
}
