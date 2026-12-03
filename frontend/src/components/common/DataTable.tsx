import { ColumnDef, flexRender, getCoreRowModel, useReactTable } from '@tanstack/react-table';
import { useTranslation } from 'react-i18next';
import LoadingSpinner from './LoadingSpinner';

interface Props<T> {
  data: T[];
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  columns: ColumnDef<T, any>[];
  loading?: boolean;
  page?: number;
  pageSize?: number;
  total?: number;
  onPageChange?: (p: number) => void;
  rowClassName?: (row: T) => string;
}

/** جدول عام مع ترقيم صفحات من جهة الخادم */
export default function DataTable<T>({ data, columns, loading, page = 1, pageSize = 20, total, onPageChange, rowClassName }: Props<T>) {
  const { t } = useTranslation();
  const table = useReactTable({ data, columns, getCoreRowModel: getCoreRowModel(), manualPagination: true });
  const pages = total ? Math.max(1, Math.ceil(total / pageSize)) : 1;
  return (
    <div className="card !p-0 overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead className="bg-slate-50 text-slate-600">
            {table.getHeaderGroups().map((hg) => (
              <tr key={hg.id}>
                {hg.headers.map((h) => (
                  <th key={h.id} className="px-4 py-3 text-start font-semibold whitespace-nowrap">
                    {flexRender(h.column.columnDef.header, h.getContext())}
                  </th>
                ))}
              </tr>
            ))}
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={columns.length}><LoadingSpinner /></td></tr>
            ) : data.length === 0 ? (
              <tr><td colSpan={columns.length} className="text-center py-10 text-slate-400">{t('common.noData')}</td></tr>
            ) : table.getRowModel().rows.map((r) => (
              <tr key={r.id} className={`border-t border-slate-100 hover:bg-slate-50 ${rowClassName?.(r.original) || ''}`}>
                {r.getVisibleCells().map((c) => (
                  <td key={c.id} className="px-4 py-3 whitespace-nowrap">{flexRender(c.column.columnDef.cell, c.getContext())}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {onPageChange && total !== undefined && (
        <div className="flex items-center justify-between px-4 py-3 border-t border-slate-100 text-sm">
          <span className="text-slate-500">{t('common.page')} {page} / {pages} ({total})</span>
          <div className="flex gap-2">
            <button className="btn-outline !py-1" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>{t('common.prev')}</button>
            <button className="btn-outline !py-1" disabled={page >= pages} onClick={() => onPageChange(page + 1)}>{t('common.next')}</button>
          </div>
        </div>
      )}
    </div>
  );
}
