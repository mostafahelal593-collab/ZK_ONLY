import { createColumnHelper } from '@tanstack/react-table';
import { useTranslation } from 'react-i18next';
import { Info } from 'lucide-react';
import DataTable from '@/components/common/DataTable';
import ShiftBadge from './ShiftBadge';
import { fmtTime } from '@/utils/dateUtils';
import { confidenceClass, statusClass, minutes } from '@/utils/formatters';
import type { Any } from '@/store/api';

const ch = createColumnHelper<Any>();
const ROW_BG: Record<string, string> = { present: 'bg-green-50/40', late: 'bg-yellow-50/60', absent: 'bg-red-50/60' };

interface Props {
  data: Any[]; loading?: boolean; page?: number; total?: number; pageSize?: number;
  onPageChange?: (p: number) => void; onExplain?: (tx: Any) => void; compact?: boolean;
}

export default function AttendanceTable({ data, loading, page, total, pageSize, onPageChange, onExplain, compact }: Props) {
  const { t } = useTranslation();
  const cols = [
    ch.accessor('date', { header: t('common.date') }),
    ch.accessor((r) => r.employee_name || r.employee, { id: 'emp', header: t('att.employee') }),
    ch.display({ id: 'shift', header: t('att.shift'), cell: (c) => <ShiftBadge name={c.row.original.shift_name} color={c.row.original.shift_color} /> }),
    ch.accessor('check_in_time', { header: t('att.in'), cell: (c) => fmtTime(c.getValue()) }),
    ch.accessor('check_out_time', { header: t('att.out'), cell: (c) => fmtTime(c.getValue()) }),
    ch.accessor('status', {
      header: t('emp.status'),
      cell: (c) => <span className={`badge ${statusClass(c.getValue())}`}>{t(`status.${c.getValue()}`, { defaultValue: c.getValue() })}</span>,
    }),
    ...(compact ? [] : [ch.accessor('late_minutes', { header: t('status.late'), cell: (c) => (c.getValue() ? minutes(c.getValue()) : '—') })]),
    ch.accessor('shift_match_confidence', {
      header: t('att.confidence'),
      cell: (c) => { const v = Number(c.getValue() || 0); return <span className={`font-bold ${confidenceClass(v)}`}>{v.toFixed(0)}%</span>; },
    }),
    ...(onExplain ? [ch.display({
      id: 'explain', header: '',
      cell: (c) => <button className="text-brand-600 hover:underline inline-flex items-center gap-1" onClick={() => onExplain(c.row.original)}><Info size={14} />{t('att.explain')}</button>,
    })] : []),
  ];
  return (
    <DataTable data={data} columns={cols} loading={loading} page={page} total={total} pageSize={pageSize}
      onPageChange={onPageChange} rowClassName={(r) => ROW_BG[r.status] || ''} />
  );
}
