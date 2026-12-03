import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { createColumnHelper } from '@tanstack/react-table';
import toast from 'react-hot-toast';
import { Plus, Pencil, Power, ArrowLeftRight, Eye } from 'lucide-react';
import DataTable from '@/components/common/DataTable';
import SearchFilter, { Filters } from '@/components/common/SearchFilter';
import { useBranchesQuery, useDepartmentsQuery, useEmployeeActionMutation, useEmployeesQuery, type Any } from '@/store/api';
import { apiError, statusClass } from '@/utils/formatters';

const ch = createColumnHelper<Any>();
const PAGE_SIZE = 20;

export default function EmployeeListPage() {
  const { t } = useTranslation();
  const nav = useNavigate();
  const [f, setF] = useState<Filters>({});
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const [transfer, setTransfer] = useState<Any | null>(null);
  const [tb, setTb] = useState({ branch: '', department: '', reason: '' });
  const { data, isLoading } = useEmployeesQuery({ ...f, employment_status: status, page, page_size: PAGE_SIZE });
  const [act, { isLoading: acting }] = useEmployeeActionMutation();
  const { data: branches } = useBranchesQuery();
  const { data: depts } = useDepartmentsQuery(tb.branch ? { branch: tb.branch } : undefined);

  const run = async (id: number, action: 'activate' | 'deactivate' | 'transfer', body?: Any) => {
    try { await act({ id, action, body }).unwrap(); toast.success(t('common.saved')); setTransfer(null); }
    catch (e) { toast.error(apiError(e)); }
  };

  const cols = [
    ch.accessor('employee_id', { header: t('emp.id') }),
    ch.accessor('name_ar', { header: t('emp.name'), cell: (c) => <Link className="text-brand-700 font-semibold hover:underline" to={`/employees/${c.row.original.id}`}>{c.getValue()}</Link> }),
    ch.accessor('branch_name', { header: t('common.branch') }),
    ch.accessor('department_name', { header: t('common.department') }),
    ch.accessor((r) => r.shift_name || r.default_shift_name || '—', { id: 'shift', header: t('emp.shift') }),
    ch.accessor('employment_status', { header: t('emp.status'), cell: (c) => <span className={`badge ${statusClass(c.getValue())}`}>{t(`status.${c.getValue()}`, { defaultValue: c.getValue() })}</span> }),
    ch.display({
      id: 'actions', header: t('common.actions'),
      cell: (c) => {
        const e = c.row.original; const active = e.employment_status === 'active';
        return (
          <div className="flex gap-1">
            <button title={t('emp.details')} className="p-1.5 rounded hover:bg-slate-100" onClick={() => nav(`/employees/${e.id}`)}><Eye size={16} /></button>
            <button title={t('common.edit')} className="p-1.5 rounded hover:bg-slate-100" onClick={() => nav(`/employees/${e.id}/edit`)}><Pencil size={16} /></button>
            <button title={active ? t('emp.deactivate') : t('emp.activate')} disabled={acting}
              className={`p-1.5 rounded hover:bg-slate-100 ${active ? 'text-red-600' : 'text-green-600'}`}
              onClick={() => run(e.id, active ? 'deactivate' : 'activate', { reason: 'from UI' })}><Power size={16} /></button>
            <button title={t('emp.transfer')} className="p-1.5 rounded hover:bg-slate-100 text-brand-600" onClick={() => { setTransfer(e); setTb({ branch: '', department: '', reason: '' }); }}><ArrowLeftRight size={16} /></button>
          </div>
        );
      },
    }),
  ];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-extrabold text-brand-900">{t('nav.employees')}</h1>
        <Link to="/employees/new" className="btn-primary"><Plus size={16} />{t('emp.new')}</Link>
      </div>
      <SearchFilter value={f} onChange={(v) => { setF(v); setPage(1); }}>
        <select className="input" value={status} onChange={(e) => { setStatus(e.target.value); setPage(1); }}>
          <option value="">{t('emp.status')}: {t('common.all')}</option>
          <option value="active">{t('status.active')}</option>
          <option value="inactive">{t('status.inactive')}</option>
        </select>
      </SearchFilter>
      <DataTable data={data?.results || []} columns={cols} loading={isLoading} page={page} pageSize={PAGE_SIZE} total={data?.count || 0} onPageChange={setPage} />

      {transfer && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick={() => setTransfer(null)}>
          <div className="bg-white rounded-2xl p-6 w-full max-w-md space-y-3" onClick={(e) => e.stopPropagation()}>
            <h3 className="font-bold text-lg">{t('emp.transfer')}: {transfer.name_ar}</h3>
            <select className="input" value={tb.branch} onChange={(e) => setTb({ ...tb, branch: e.target.value, department: '' })}>
              <option value="">{t('common.branch')}</option>
              {branches?.results?.map((b: Any) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}
            </select>
            <select className="input" value={tb.department} onChange={(e) => setTb({ ...tb, department: e.target.value })}>
              <option value="">{t('common.department')}</option>
              {depts?.results?.map((d: Any) => <option key={d.id} value={d.id}>{d.name_ar}</option>)}
            </select>
            <textarea className="input" placeholder={t('review.notes')} value={tb.reason} onChange={(e) => setTb({ ...tb, reason: e.target.value })} />
            <div className="flex gap-2 justify-end">
              <button className="btn-outline" onClick={() => setTransfer(null)}>{t('common.cancel')}</button>
              <button className="btn-primary" disabled={!tb.branch || !tb.department || acting}
                onClick={() => run(transfer.id, 'transfer', { to_branch: Number(tb.branch), to_department: Number(tb.department), reason: tb.reason, transfer_date: new Date().toISOString().slice(0, 10) })}>{t('common.save')}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
