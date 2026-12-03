import { useTranslation } from 'react-i18next';
import { Search } from 'lucide-react';
import { useBranchesQuery, useDepartmentsQuery } from '@/store/api';

export interface Filters { search?: string; branch?: string; department?: string; date_from?: string; date_to?: string }

interface Props { value: Filters; onChange: (f: Filters) => void; showSearch?: boolean; showDates?: boolean; children?: React.ReactNode }

/** شريط تصفية موحد: بحث + فرع + قسم + نطاق تاريخ */
export default function SearchFilter({ value, onChange, showSearch = true, showDates = false, children }: Props) {
  const { t } = useTranslation();
  const { data: branches } = useBranchesQuery();
  const { data: depts } = useDepartmentsQuery(value.branch ? { branch: value.branch } : undefined);
  const set = (k: keyof Filters, v: string) => onChange({ ...value, [k]: v, ...(k === 'branch' ? { department: '' } : {}) });
  return (
    <div className="card grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3 items-end">
      {showSearch && (
        <div className="relative lg:col-span-2">
          <Search size={16} className="absolute top-3 start-3 text-slate-400" />
          <input className="input ps-9" placeholder={t('common.search')} value={value.search || ''} onChange={(e) => set('search', e.target.value)} />
        </div>
      )}
      <select className="input" value={value.branch || ''} onChange={(e) => set('branch', e.target.value)}>
        <option value="">{t('common.branch')}: {t('common.all')}</option>
        {branches?.results?.map((b: { id: number; name_ar: string }) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}
      </select>
      <select className="input" value={value.department || ''} onChange={(e) => set('department', e.target.value)}>
        <option value="">{t('common.department')}: {t('common.all')}</option>
        {depts?.results?.map((d: { id: number; name_ar: string }) => <option key={d.id} value={d.id}>{d.name_ar}</option>)}
      </select>
      {showDates && (
        <>
          <label className="text-xs text-slate-500">{t('common.from')}<input type="date" className="input" value={value.date_from || ''} onChange={(e) => set('date_from', e.target.value)} /></label>
          <label className="text-xs text-slate-500">{t('common.to')}<input type="date" className="input" value={value.date_to || ''} onChange={(e) => set('date_to', e.target.value)} /></label>
        </>
      )}
      {children}
    </div>
  );
}
