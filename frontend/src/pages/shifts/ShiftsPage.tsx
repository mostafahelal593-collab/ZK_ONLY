import { useState } from 'react';
import { useForm } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import { Plus, Pencil, Trash2, Moon } from 'lucide-react';
import LoadingSpinner from '@/components/common/LoadingSpinner';
import { useDeleteShiftMutation, useSaveShiftMutation, useShiftsQuery, type Any } from '@/store/api';
import { apiError, apiFieldErrors } from '@/utils/formatters';

const TYPES: Record<string, string> = { morning: 'صباحية', evening: 'مسائية', night: 'ليلية', administrative: 'إدارية', custom: 'مخصصة', flexible: 'مرنة' };
const FIXED_ONLY = ['start_time', 'end_time'];
const FLEX_ONLY = ['window_start', 'window_end', 'min_hours'];

export default function ShiftsPage() {
  const { t } = useTranslation();
  const { data, isLoading } = useShiftsQuery();
  const [save, { isLoading: saving }] = useSaveShiftMutation();
  const [del] = useDeleteShiftMutation();
  const [editing, setEditing] = useState<Any | null>(null);
  const { register, handleSubmit, reset, watch, setError, clearErrors, formState: { errors } } = useForm<Any>();
  const isFlex = watch('shift_type') === 'flexible';
  const err = (k: string) => (errors[k]?.message ? <p className="text-xs text-red-600 mt-1">{String(errors[k]?.message)}</p> : null);

  const open = (s: Any | null) => {
    setEditing(s || {});
    reset(s || { shift_type: 'morning', grace_period_minutes: 15, early_departure_minutes: 0, break_duration_minutes: 0, required_work_hours: 8, color_code: '#4F46E5', is_active: true });
  };
  const onSubmit = handleSubmit(async (v) => {
    clearErrors();
    const body = { ...v };
    ['id', 'created_at', 'updated_at', 'created_by', 'updated_by', 'is_overnight', 'is_deleted', 'deleted_at', 'is_flexible'].forEach((k) => delete body[k]);
    // نرسل فقط حقول النوع المختار
    (isFlex ? FIXED_ONLY : FLEX_ONLY).forEach((k) => delete body[k]);
    Object.keys(body).forEach((k) => { if (body[k] === '') body[k] = null; });
    if (!isFlex && body.grace_period_minutes == null) body.grace_period_minutes = 15;
    try { await save({ id: editing?.id, body }).unwrap(); toast.success(t('common.saved')); setEditing(null); }
    catch (e) {
      const fields = apiFieldErrors(e);
      Object.entries(fields).forEach(([k, m]) => setError(k, { type: 'server', message: m }));
      toast.error(apiError(e));
    }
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
              {s.is_flexible ? (
                <div className="my-2 text-end">
                  <div className="text-xs text-slate-500">نافذة الدخول</div>
                  <div dir="ltr" className="text-2xl font-extrabold text-brand-800">{s.window_start?.slice(0, 5)} → {s.window_end?.slice(0, 5)}</div>
                  <div className="text-xs text-slate-600">الحد الأدنى: {s.min_hours} ساعة</div>
                </div>
              ) : (
                <div dir="ltr" className="text-2xl font-extrabold text-brand-800 my-2 text-end">{s.start_time?.slice(0, 5)} → {s.end_time?.slice(0, 5)}</div>
              )}
              <div className="text-xs text-slate-500 flex flex-wrap gap-3">
                <span>سماح: {s.grace_period_minutes}د</span>{!s.is_flexible && <span>ساعات: {s.required_work_hours}</span>}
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
            <div><label className="label">الاسم *</label><input className="input" {...register('name_ar', { required: 'الاسم مطلوب' })} />{err('name_ar')}</div>
            <div><label className="label">الكود *</label><input className="input" {...register('code', { required: 'الكود مطلوب' })} />{err('code')}</div>
            <div><label className="label">النوع</label><select className="input" {...register('shift_type')}>{Object.entries(TYPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>{err('shift_type')}</div>
            <div><label className="label">اللون</label><input type="color" className="input h-10" {...register('color_code')} /></div>
            {isFlex ? (
              <>
                <p className="col-span-2 text-xs text-slate-500 bg-slate-50 rounded p-2">الوردية المرنة: الموظف يدخل في أي وقت داخل نافذة الدخول، والتأخير يُحسب بعد نهاية النافذة + السماح، والانصراف المبكر = أقل من الحد الأدنى للساعات.</p>
                <div><label className="label">بداية نافذة الدخول *</label><input type="time" className="input" {...register('window_start', { required: 'بداية نافذة الدخول مطلوبة' })} />{err('window_start')}</div>
                <div><label className="label">نهاية نافذة الدخول *</label><input type="time" className="input" {...register('window_end', { required: 'نهاية نافذة الدخول مطلوبة' })} />{err('window_end')}</div>
                <div><label className="label">الحد الأدنى للساعات *</label><input type="number" step="0.25" min="0.25" max="24" className="input" {...register('min_hours', { required: 'الحد الأدنى للساعات مطلوب' })} />{err('min_hours')}</div>
                <div><label className="label">فترة السماح (د) — اختياري</label><input type="number" className="input" {...register('grace_period_minutes')} />{err('grace_period_minutes')}</div>
                <div><label className="label">انصراف مبكر مسموح (د)</label><input type="number" className="input" {...register('early_departure_minutes')} />{err('early_departure_minutes')}</div>
                <div><label className="label">الاستراحة (د)</label><input type="number" className="input" {...register('break_duration_minutes')} />{err('break_duration_minutes')}</div>
              </>
            ) : (
              <>
                <div><label className="label">البداية *</label><input type="time" className="input" {...register('start_time', { required: 'وقت البداية مطلوب' })} />{err('start_time')}</div>
                <div><label className="label">النهاية *</label><input type="time" className="input" {...register('end_time', { required: 'وقت النهاية مطلوب' })} />{err('end_time')}</div>
                <div><label className="label">فترة السماح (د)</label><input type="number" className="input" {...register('grace_period_minutes')} />{err('grace_period_minutes')}</div>
                <div><label className="label">انصراف مبكر مسموح (د)</label><input type="number" className="input" {...register('early_departure_minutes')} />{err('early_departure_minutes')}</div>
                <div><label className="label">الاستراحة (د)</label><input type="number" className="input" {...register('break_duration_minutes')} />{err('break_duration_minutes')}</div>
                <div><label className="label">ساعات العمل</label><input type="number" step="0.5" className="input" {...register('required_work_hours')} />{err('required_work_hours')}</div>
              </>
            )}
            {err('non_field_errors')}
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
