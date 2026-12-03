import { useEffect } from 'react';
import { useForm } from 'react-hook-form';
import { useNavigate, useParams } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import { useBranchesQuery, useDepartmentsQuery, useEmployeeQuery, usePositionsQuery, useSaveEmployeeMutation, type Any } from '@/store/api';
import { apiError } from '@/utils/formatters';

const FIELDS: { name: string; label: string; type?: string; required?: boolean }[] = [
  { name: 'name_ar', label: 'الاسم بالعربية', required: true },
  { name: 'name_en', label: 'الاسم بالإنجليزية' },
  { name: 'national_id', label: 'الرقم القومي' },
  { name: 'device_user_id', label: 'رقم المستخدم على جهاز البصمة', type: 'number' },
  { name: 'phone', label: 'الهاتف' },
  { name: 'whatsapp_number', label: 'رقم واتساب (بالصيغة الدولية)' },
  { name: 'email', label: 'البريد الإلكتروني', type: 'email' },
  { name: 'joining_date', label: 'تاريخ التعيين', type: 'date' },
];

export default function EmployeeFormPage() {
  const { id } = useParams();
  const { t } = useTranslation();
  const nav = useNavigate();
  const { data: emp, isLoading } = useEmployeeQuery(id!, { skip: !id });
  const { register, handleSubmit, reset, watch } = useForm<Any>({ defaultValues: { employment_type: 'full_time' } });
  const branch = watch('branch');
  const { data: branches } = useBranchesQuery();
  const { data: depts } = useDepartmentsQuery(branch ? { branch } : undefined);
  const { data: positions } = usePositionsQuery();
  const [save, { isLoading: saving }] = useSaveEmployeeMutation();

  useEffect(() => { if (emp) reset(emp); }, [emp, reset]);

  const onSubmit = handleSubmit(async (v) => {
    const body: Any = {};
    [...FIELDS.map((f) => f.name), 'branch', 'department', 'position', 'employment_type', 'notes'].forEach((k) => {
      body[k] = v[k] === '' || v[k] === undefined ? null : v[k];
    });
    ['name_en', 'national_id', 'phone', 'whatsapp_number', 'email', 'notes'].forEach((k) => { if (body[k] === null) body[k] = ''; });
    try {
      const r = await save({ id, body }).unwrap();
      toast.success(t('common.saved'));
      nav(`/employees/${r.id}`);
    } catch (e) { toast.error(apiError(e)); }
  });

  if (id && isLoading) return <LoadingSpinner />;
  return (
    <div className="space-y-4 max-w-4xl">
      <h1 className="text-2xl font-extrabold text-brand-900">{id ? `${t('common.edit')}: ${emp?.name_ar || ''}` : t('emp.new')}</h1>
      <form onSubmit={onSubmit} className="card grid sm:grid-cols-2 gap-4">
        {FIELDS.map((f) => (
          <div key={f.name}>
            <label className="label">{f.label}{f.required && ' *'}</label>
            <input type={f.type || 'text'} className="input" {...register(f.name, { required: f.required })} />
          </div>
        ))}
        <div>
          <label className="label">{t('common.branch')}</label>
          <select className="input" {...register('branch')}>
            <option value="">—</option>
            {branches?.results?.map((b: Any) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}
          </select>
        </div>
        <div>
          <label className="label">{t('common.department')}</label>
          <select className="input" {...register('department')}>
            <option value="">—</option>
            {depts?.results?.map((d: Any) => <option key={d.id} value={d.id}>{d.name_ar}</option>)}
          </select>
        </div>
        <div>
          <label className="label">{t('emp.position')}</label>
          <select className="input" {...register('position')}>
            <option value="">—</option>
            {positions?.results?.map((p: Any) => <option key={p.id} value={p.id}>{p.name_ar}</option>)}
          </select>
        </div>
        <div>
          <label className="label">نوع التوظيف</label>
          <select className="input" {...register('employment_type')}>
            <option value="full_time">دوام كامل</option>
            <option value="part_time">دوام جزئي</option>
            <option value="contract">عقد</option>
          </select>
        </div>
        <div className="sm:col-span-2">
          <label className="label">ملاحظات</label>
          <textarea className="input" rows={3} {...register('notes')} />
        </div>
        <div className="sm:col-span-2 flex gap-2 justify-end">
          <button type="button" className="btn-outline" onClick={() => nav(-1)}>{t('common.cancel')}</button>
          <button type="submit" className="btn-primary" disabled={saving}>{t('common.save')}</button>
        </div>
      </form>
    </div>
  );
}
