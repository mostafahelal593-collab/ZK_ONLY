import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import { Plus, Pencil, Trash2, Moon } from 'lucide-react';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import { useDeleteShiftMutation, useSaveShiftMutation, useShiftsQuery, type Any } from '@/store/api';
import { apiError } from '@/utils/formatters';

const TYPES: Record<string, string> = { morning: 'صباحية', evening: 'مسائية', night: 'ليلية', flexible: 'مرنة' };

export default function ShiftsPage() {
  const { t } = useTranslation();
  const { data, isLoading } = useShiftsQuery();
  const [save, { isLoading: saving }] = useSaveShiftMutation();
  const [del] = useDeleteShiftMutation();
  const [editing, setEditing] = useState<Any | null>(null);
  const { register, handleSubmit, reset } = useForm<Any>();

  const open = (s: Any | null) => {
    setEditing(s || {});
    reset(s || { shift_type: 'morning', grace_period_minutes: 15, early_departure_minutes: 0, break_duration_minutes: 0, required_work_hours: 8, color_code: '#4F46E5', is_active: true });
  };
  const onSubmit = handleSubmit(async (v) => {
    const body = { ...v };
    ['id', 'created_at', 'updated_at', 'created_by', 'updated_by', 'is_overnight', 'is_deleted', 'deleted_at'].forEach((k) => delete body[k]);
    try { await save({ id: editing?.id, body }).unwrap(); toast.success(t('common.saved')); setEditing(null); }
    catch (e) { toast.error(apiError(e)); }
  });
  const remove = async (s: Any) => {
    if (!confirm(`حذف ${s.name_ar}؟`)) return;
    try { await del(s.id).unwrap(); toast.success(t('common.saved')); } catch (e) { toast.error(apiError(e)); }
  };

  return (
    <div className="space-y-4">
      <div className="flex justify-between items-center">
        <h1 className="text-2xl font-extrabold text-brand-900">{t('nav.shifts')}</h1>
        <button className="btn-primary" onClick={() => open(null)}><Plus size={16} />{t('common.add')}</button>
      </div>
      {isLoading ? <LoadingSpinner /> : (
        <div className="grid sm:grid-cols-2 xl:grid-cols-3 gap-4">
          {(data?.results || []).map((s: Any) => (
            <div key={s.id} className="card border-s-4" style={{ borderInlineStartColor: s.color_code }}>
              <div className="flex justify-between">
                <div>
                  <div className="font-bold text-lg">{s.name_ar} {s.is_overnight && <Moon size={14} className="inline text-violet-600" />}</div>
                  <div className="text-xs text-slate-500">{s.code} • {TYPES[s.shift_type] || s.shift_type}</div>
                </div>
                <div className="flex gap-1">
                  <button className="p-1.5 rounded hover:bg-slate-100" onClick={() => open(s)}><Pencil size={16} /></button>
                  <button className="p-1.5 rounded hover:bg-slate-100 text-red-600" onClick={() => remove(s)}><Trash2 size={16} /></button>
                </div>
              </div>
              <div dir="ltr" className="text-2xl font-extrabold text-brand-800 my-2 text-end">{s.start_time?.slice(0, 5)} → {s.end_time?.slice(0, 5)}</div>
              <div className="text-xs text-slate-500 flex flex-wrap gap-3">
                <span>سماح: {s.grace_period_minutes}د</span><span>ساعات: {s.required_work_hours}</span>
                <span className={`badge ${s.is_active ? 'bg-green-100 text-green-700' : 'bg-slate-100'}`}>{s.is_active ? t('status.active') : t('status.inactive')}</span>
              </div>
            </div>
          ))}
        </div>
      )}
      {editing && (
        <div className="fixed inset-0 bg-black/50 z-50 flex items-center justify-center p-4" onClick={() => setEditing(null)}>
          <form onSubmit={onSubmit} className="bg-white rounded-2xl p-6 w-full max-w-lg grid grid-cols-2 gap-3 max-h-[90vh] overflow-y-auto" onClick={(e) => e.stopPropagation()}>
            <h3 className="col-span-2 font-bold text-lg">{editing.id ? t('common.edit') : t('common.add')}</h3>
            <div><label className="label">الاسم *</label><input className="input" {...register('name_ar', { required: true })} /></div>
            <div><label className="label">الكود *</label><input className="input" {...register('code', { required: true })} /></div>
            <div><label className="label">النوع</label><select className="input" {...register('shift_type')}>{Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></div>
            <div><label className="label">اللون</label><input type="color" className="input h-10" {...register('color_code')} /></div>
            <div><label className="label">البداية *</label><input type="time" className="input" {...register('start_time', { required: true })} /></div>
            <div><label className="label">النهاية *</label><input type="time" className="input" {...register('end_time', { required: true })} /></div>
            <div><label className="label">فترة السماح (د)</label><input type="number" className="input" {...register('grace_period_minutes')} /></div>
            <div><label className="label">انصراف مبكر مسموح (د)</label><input type="number" className="input" {...register('early_departure_minutes')} /></div>
            <div><label className="label">الاستراحة (د)</label><input type="number" className="input" {...register('break_duration_minutes')} /></div>
            <div><label className="label">ساعات العمل</label><input type="number" step="0.5" className="input" {...register('required_work_hours')} /></div>
            <label className="col-span-2 flex items-center gap-2 text-sm"><input type="checkbox" {...register('is_active')} /> {t('status.active')}</label>
            <div className="col-span-2 flex gap-2 justify-end">
              <button type="button" className="btn-outline" onClick={() => setEditing(null)}>{t('common.cancel')}</button>
              <button className="btn-primary" disabled={saving}>{t('common.save')}</button>
            </div>
          </form>
        </div>
      )}
    </div>
  );
}
