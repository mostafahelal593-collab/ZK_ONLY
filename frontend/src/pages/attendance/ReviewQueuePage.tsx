import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { AlertTriangle } from 'lucide-react';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import ShiftBadge from '@/components/attendance/ShiftBadge';
import ReviewModal from '@/components/attendance/ReviewModal';
import { useReviewQueueQuery, type Any } from '@/store/api';
import { fmtTime } from '@/utils/dateUtils';
import { confidenceClass } from '@/utils/formatters';

export default function ReviewQueuePage() {
  const { t } = useTranslation();
  const { data, isLoading } = useReviewQueueQuery({ page_size: 100 });
  const [sel, setSel] = useState<Any | null>(null);
  const items: Any[] = Array.isArray(data) ? data : data?.results || [];

  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900">{t('review.title')} <span className="badge bg-red-100 text-red-700">{data?.count ?? items.length}</span></h1>
      {isLoading ? <LoadingSpinner /> : items.length === 0 ? (
        <div className="card text-center text-slate-400 py-12">✅ {t('common.noData')}</div>
      ) : (
        <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4">
          {items.map((tx) => {
            const c = Number(tx.shift_match_confidence || 0);
            const reasons: string[] = tx.shift_match_explanation?.reasons || [];
            return (
              <div key={tx.id} className="card space-y-2">
                <div className="flex justify-between items-start">
                  <div><div className="font-bold">{tx.employee_name}</div><div className="text-xs text-slate-500">{tx.employee_code} • {tx.date}</div></div>
                  <span className={`text-xl font-extrabold ${confidenceClass(c)}`}>{c.toFixed(0)}%</span>
                </div>
                <div className="flex items-center gap-2 text-sm">
                  <ShiftBadge name={tx.shift_name} color={tx.shift_color} />
                  <span className="text-slate-500">{fmtTime(tx.check_in_time)} → {fmtTime(tx.check_out_time)}</span>
                </div>
                <div className="text-xs bg-amber-50 text-amber-800 rounded-lg p-2 flex gap-2">
                  <AlertTriangle size={14} className="shrink-0 mt-0.5" />
                  <span>{c < 60 ? t('review.lowConfidence') : ''} {tx.anomaly_type} {reasons.slice(0, 2).join(' • ')}</span>
                </div>
                <button className="btn-primary w-full justify-center" onClick={() => setSel(tx)}>{t('att.explain')} / {t('nav.review')}</button>
              </div>
            );
          })}
        </div>
      )}
      <ReviewModal tx={sel} onClose={() => setSel(null)} />
    </div>
  );
}
