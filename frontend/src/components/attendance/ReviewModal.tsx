import { useState } from 'react';
import Modal from 'react-modal';
import toast from 'react-hot-toast';
import { useTranslation } from 'react-i18next';
import { X } from 'lucide-react';
import { useReviewMutation, useShiftsQuery, type Any } from '@/store/api';
import { apiError } from '@/utils/formatters';

Modal.setAppElement('#root');

/** يعرض شرح قرار المحرك ويتيح المراجعة اليدوية (قبول / تعيين وردية / تبرير) */
export default function ReviewModal({ tx, onClose, readOnly }: { tx: Any | null; onClose: () => void; readOnly?: boolean }) {
  const { t } = useTranslation();
  const { data: shifts } = useShiftsQuery();
  const [review, { isLoading }] = useReviewMutation();
  const [shift, setShift] = useState<string>('');
  const [status, setStatus] = useState<string>('');
  const [notes, setNotes] = useState('');

  if (!tx) return null;
  const expl = tx.shift_match_explanation || {};
  const candidates: Any[] = expl.candidates || expl.scores || [];
  const reasons: string[] = expl.reasons || (expl.reason ? [expl.reason] : []);

  const submit = async (body: Any) => {
    try {
      await review({ id: tx.id, body: { ...body, notes: notes || body.notes } }).unwrap();
      toast.success(t('common.saved'));
      onClose();
    } catch (e) { toast.error(apiError(e)); }
  };

  return (
    <Modal isOpen onRequestClose={onClose} className="bg-white rounded-2xl max-w-2xl w-[95%] mx-auto mt-16 p-6 outline-none max-h-[85vh] overflow-y-auto"
      overlayClassName="fixed inset-0 bg-black/50 z-50">
      <div className="flex justify-between items-center mb-4">
        <h3 className="text-lg font-bold">{t('att.explain')} — {tx.employee_name}</h3>
        <button onClick={onClose}><X /></button>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm mb-4">
        <div><div className="text-slate-500">{t('common.date')}</div><b>{tx.date}</b></div>
        <div><div className="text-slate-500">{t('att.shift')}</div><b>{tx.shift_name || '—'}</b></div>
        <div><div className="text-slate-500">{t('att.confidence')}</div><b>{Number(tx.shift_match_confidence || 0).toFixed(0)}%</b></div>
        <div><div className="text-slate-500">Method</div><b>{tx.shift_match_method || '—'}</b></div>
      </div>
      {Number(tx.shift_match_confidence) < 60 && (
        <div className="bg-red-50 text-red-700 rounded-lg p-3 text-sm mb-3">⚠️ {t('review.lowConfidence')}{tx.anomaly_type ? ` — ${tx.anomaly_type}` : ''}</div>
      )}
      {reasons.length > 0 && <ul className="list-disc ps-5 text-sm mb-3 space-y-1">{reasons.map((r, i) => <li key={i}>{r}</li>)}</ul>}
      {candidates.length > 0 && (
        <table className="w-full text-xs mb-3 border">
          <thead className="bg-slate-50"><tr>{Object.keys(candidates[0]).map((k) => <th key={k} className="p-2 text-start">{k}</th>)}</tr></thead>
          <tbody>{candidates.map((c, i) => <tr key={i} className="border-t">{Object.values(c).map((v, j) => <td key={j} className="p-2">{typeof v === 'object' ? JSON.stringify(v) : String(v)}</td>)}</tr>)}</tbody>
        </table>
      )}
      <details className="mb-4"><summary className="cursor-pointer text-sm text-slate-500">JSON</summary>
        <pre dir="ltr" className="bg-slate-900 text-green-300 text-xs p-3 rounded-lg overflow-x-auto">{JSON.stringify(expl, null, 2)}</pre>
      </details>

      {!readOnly && (
        <div className="space-y-3 border-t pt-4">
          <label className="label">{t('review.notes')}</label>
          <textarea className="input" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
          <div className="grid sm:grid-cols-2 gap-3">
            <select className="input" value={shift} onChange={(e) => setShift(e.target.value)}>
              <option value="">{t('review.assign')}...</option>
              {shifts?.results?.map((s: Any) => <option key={s.id} value={s.id}>{s.name_ar || s.name} ({s.start_time?.slice(0, 5)}-{s.end_time?.slice(0, 5)})</option>)}
            </select>
            <select className="input" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">{t('emp.status')}...</option>
              {['present', 'late', 'absent', 'early_departure', 'missing_checkout', 'leave'].map((s) => <option key={s} value={s}>{t(`status.${s}`, { defaultValue: s })}</option>)}
            </select>
          </div>
          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" disabled={isLoading || !tx.shift} onClick={() => submit({ shift: tx.shift })}>{t('review.accept')}</button>
            <button className="btn-outline" disabled={isLoading || !shift} onClick={() => submit({ shift: Number(shift), ...(status ? { status } : {}) })}>{t('review.assign')}</button>
            <button className="btn-outline" disabled={isLoading || !notes} onClick={() => submit({ status: status || 'present', late_minutes: 0, notes })}>{t('review.justify')}</button>
          </div>
        </div>
      )}
    </Modal>
  );
}
