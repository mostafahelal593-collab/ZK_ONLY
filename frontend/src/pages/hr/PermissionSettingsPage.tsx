import { useCallback, useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Plus, Save, Settings2, Trash2 } from 'lucide-react';
import { permitsApi, ROLES, type ApprovalSetting, type PermSettings } from '@/api/hr';
import { DeptSelect, Empty, Th, toastErr, useBranches, useDepts } from '@/components/common/ui';

const REQ_TYPES: { v: ApprovalSetting['request_type']; l: string }[] = [{ v: 'leave', l: 'إجازة' }, { v: 'permission', l: 'إذن' }, { v: 'shift_override', l: 'تبديل وردية' }];
const emptyS = (): PermSettings => ({ branch: null, department: null, max_monthly_permission_hours: 4, allow_late_in: true, allow_early_out: true, allow_hours_during_day: true, max_permission_per_day: 1 });

export default function PermissionSettingsPage() {
  const [list, setList] = useState<PermSettings[]>([]);
  const [f, setF] = useState<PermSettings>(emptyS());
  const [appr, setAppr] = useState<ApprovalSetting[]>([]);
  const branches = useBranches();
  const depts = useDepts();
  const load = useCallback(() => {
    permitsApi.settings().then(setList).catch(toastErr);
    permitsApi.approvals().then(setAppr).catch(toastErr);
  }, []);
  useEffect(load, [load]);
  const save = async () => { try { await permitsApi.saveSettings(f); toast.success('تم الحفظ (مسجل في سجل التدقيق)'); setF(emptyS()); load(); } catch (e) { toastErr(e); } };
  const del = async (s: PermSettings) => { if (!confirm('حذف هذا الإعداد؟')) return; try { await permitsApi.removeSettings(s.id!); load(); } catch (e) { toastErr(e); } };
  const scope = (s: PermSettings) => (s.department ? `قسم: ${depts.find((d) => d.id === s.department)?.name || s.department}` : s.branch ? `فرع: ${branches.find((b) => b.id === s.branch)?.name_ar || s.branch}` : 'عام (الافتراضي)');
  const apprFor = (t: ApprovalSetting['request_type']) => appr.find((a) => a.request_type === t) || { request_type: t, level_1_role: 'dept_manager', level_2_role: '', auto_approve_after_hours: null };
  const saveAppr = async (a: ApprovalSetting) => { try { await permitsApi.saveApproval(a); toast.success('تم حفظ مسار الموافقة'); load(); } catch (e) { toastErr(e); } };
  const chk = (k: keyof PermSettings, l: string) => <label className="text-xs flex items-center gap-1"><input type="checkbox" checked={!!f[k]} onChange={(e) => setF({ ...f, [k]: e.target.checked })} />{l}</label>;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-extrabold text-brand-900 flex items-center gap-2"><Settings2 />إعدادات الأذون والموافقات</h1>
      <div className="card space-y-3">
        <h3 className="font-bold">حدود الأذون (الأولوية: قسم ← فرع ← عام)</h3>
        <div className="flex flex-wrap gap-2 items-end">
          <label className="text-xs">الفرع<select className="input w-40" value={f.branch ?? ''} onChange={(e) => setF({ ...f, branch: e.target.value ? Number(e.target.value) : null })}>
            <option value="">عام</option>{branches.map((b) => <option key={b.id} value={b.id}>{b.name_ar}</option>)}</select></label>
          <div className="text-xs">القسم<DeptSelect value={f.department ?? ''} onChange={(v) => setF({ ...f, department: v || null })} all="—" /></div>
          <label className="text-xs w-36">ساعات شهرياً<input type="number" min="0" step="0.5" className="input" value={f.max_monthly_permission_hours} onChange={(e) => setF({ ...f, max_monthly_permission_hours: e.target.value })} /></label>
          <label className="text-xs w-32">أقصى أذون/يوم<input type="number" min="1" className="input" value={f.max_permission_per_day} onChange={(e) => setF({ ...f, max_permission_per_day: Number(e.target.value) })} /></label>
          {chk('allow_late_in', 'إذن تأخير')}{chk('allow_early_out', 'خروج مبكر')}{chk('allow_hours_during_day', 'ساعات خلال اليوم')}
          <button className="btn-primary" onClick={save}>{f.id ? <Save size={16} /> : <Plus size={16} />}{f.id ? 'حفظ' : 'إضافة'}</button>
          {f.id && <button className="btn-outline" onClick={() => setF(emptyS())}>إلغاء</button>}
        </div>
        <table className="w-full text-sm">
          <thead className="bg-slate-50"><tr><Th>النطاق</Th><Th>ساعات/شهر</Th><Th>أذون/يوم</Th><Th>الأنواع المسموحة</Th><Th /></tr></thead>
          <tbody>{list.length === 0 ? <Empty cols={5} /> : list.map((s) => (
            <tr key={s.id} className="border-t">
              <td className="p-2 font-semibold">{scope(s)}</td><td className="p-2">{Number(s.max_monthly_permission_hours)}</td><td className="p-2">{s.max_permission_per_day}</td>
              <td className="p-2 text-xs">{[s.allow_late_in && 'تأخير', s.allow_early_out && 'خروج مبكر', s.allow_hours_during_day && 'ساعات'].filter(Boolean).join('، ')}</td>
              <td className="p-2 whitespace-nowrap"><button className="text-primary-light text-xs me-3" onClick={() => setF(s)}>تعديل</button>
                <button className="text-red-600" onClick={() => del(s)}><Trash2 size={14} /></button></td>
            </tr>))}</tbody>
        </table>
      </div>
      <div className="card space-y-3">
        <h3 className="font-bold">مسارات الموافقة</h3>
        <p className="text-xs text-slate-500">المستوى الثاني اختياري — اتركه فارغاً لموافقة من مستوى واحد.</p>
        <div className="grid md:grid-cols-3 gap-3">
          {REQ_TYPES.map((t) => <ApprovalCard key={t.v} title={t.l} value={apprFor(t.v)} onSave={saveAppr} />)}
        </div>
      </div>
    </div>
  );
}

function ApprovalCard({ title, value, onSave }: { title: string; value: ApprovalSetting; onSave: (a: ApprovalSetting) => void }) {
  const [a, setA] = useState(value);
  useEffect(() => setA(value), [value]);
  return (
    <div className="border rounded-xl p-3 space-y-2">
      <div className="font-bold text-primary">{title}</div>
      <label className="text-xs block">المستوى الأول<select className="input" value={a.level_1_role} onChange={(e) => setA({ ...a, level_1_role: e.target.value })}>{ROLES.map((r) => <option key={r.v} value={r.v}>{r.l}</option>)}</select></label>
      <label className="text-xs block">المستوى الثاني<select className="input" value={a.level_2_role} onChange={(e) => setA({ ...a, level_2_role: e.target.value })}><option value="">— بدون —</option>{ROLES.map((r) => <option key={r.v} value={r.v}>{r.l}</option>)}</select></label>
      <label className="text-xs block">موافقة تلقائية بعد (ساعة)<input type="number" min="1" className="input" placeholder="معطلة" value={a.auto_approve_after_hours ?? ''} onChange={(e) => setA({ ...a, auto_approve_after_hours: e.target.value ? Number(e.target.value) : null })} /></label>
      <button className="btn-primary w-full justify-center" onClick={() => onSave(a)}><Save size={14} />حفظ</button>
    </div>
  );
}
