/** مراجعة الاعتراضات (HR/Admin): قبول بتصحيح السجل أو رفض — كلاهما بملاحظة ومسجل في التدقيق. */
import { useEffect, useState } from 'react';
import toast from 'react-hot-toast';
import { Check, X } from 'lucide-react';
import { portalApi, rows, type Objection } from '@/api/hr';
import { Badge, Modal, Empty, Th, toastErr } from '@/components/common/ui';

export default function ObjectionReviewsPage() {
  const [status, setStatus] = useState('pending');
  const [list, setList] = useState<Objection[]>([]);
  const [act, setAct] = useState<{ o: Objection; accept: boolean } | null>(null);
  const [note, setNote] = useState('');
  const [times, setTimes] = useState({ check_in_time: '', check_out_time: '' });
  const load = () => portalApi.objections({ status }).then((r) => setList(rows(r))).catch(toastErr);
  useEffect(() => { load(); }, [status]); // eslint-disable-line react-hooks/exhaustive-deps

  const decide = async () => {
    if (!act) return;
    if (!note.trim()) return toast.error('الملاحظة مطلوبة');
    try {
      if (act.accept) await portalApi.accept(act.o.id, { note, ...(act.o.objection_type === 'missing_punch' ? Object.fromEntries(Object.entries(times).filter(([, v]) => v)) : {}) });
      else await portalApi.reject(act.o.id, note);
      toast.success(act.accept ? 'تم القبول وتصحيح السجل' : 'تم الرفض');
      setAct(null); setNote(''); setTimes({ check_in_time: '', check_out_time: '' }); load();
    } catch (e) { toastErr(e); }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-extrabold text-brand-900">مراجعة الاعتراضات</h1>
        <select className="input w-40" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="pending">معلقة</option><option value="accepted">مقبولة</option><option value="rejected">مرفوضة</option><option value="">الكل</option>
        </select>
      </div>
      <div className="card overflow-x-auto">
        <table className="w-full text-sm"><thead className="bg-slate-50"><tr><Th>الموظف</Th><Th>القسم</Th><Th>النوع</Th><Th>التاريخ المتنازع عليه</Th><Th>الوصف</Th><Th>دليل</Th><Th>خصومات معلقة</Th><Th>الحالة</Th><Th /></tr></thead>
          <tbody>{list.length ? list.map((o) => (
            <tr key={o.id} className="border-t align-top">
              <td className="p-2 font-semibold">{o.employee_name}<div className="text-xs text-slate-400">{o.employee_code}</div></td>
              <td className="p-2">{o.department_name}</td><td className="p-2">{o.objection_type_display}</td><td className="p-2">{o.date}</td>
              <td className="p-2 max-w-xs whitespace-pre-wrap">{o.description}</td>
              <td className="p-2">{o.attachment ? <a href={o.attachment} target="_blank" rel="noreferrer" className="text-primary-light">فتح</a> : '—'}</td>
              <td className="p-2">{o.held_deductions.length}</td>
              <td className="p-2"><Badge status={o.status} label={o.status_display} />{o.review_note && <div className="text-xs text-slate-500 mt-1">{o.review_note} — {o.reviewed_by_name}</div>}</td>
              <td className="p-2 whitespace-nowrap">{o.status === 'pending' && <>
                <button className="btn !py-1 bg-green-600 text-white hover:bg-green-700 me-1" onClick={() => setAct({ o, accept: true })}><Check size={14} />قبول</button>
                <button className="btn btn-danger !py-1" onClick={() => setAct({ o, accept: false })}><X size={14} />رفض</button></>}</td>
            </tr>
          )) : <Empty cols={9} text="لا توجد اعتراضات" />}</tbody></table>
      </div>
      <Modal open={!!act} title={act?.accept ? 'قبول الاعتراض' : 'رفض الاعتراض'} onClose={() => setAct(null)}>
        {act && <p className="text-sm text-slate-600">{act.o.employee_name} — {act.o.objection_type_display} — {act.o.date}</p>}
        {act?.accept && act.o.objection_type === 'missing_punch' && (
          <div className="grid grid-cols-2 gap-2">
            <div><label className="label">وقت الدخول الصحيح</label><input type="time" className="input" value={times.check_in_time} onChange={(e) => setTimes({ ...times, check_in_time: e.target.value })} /></div>
            <div><label className="label">وقت الخروج الصحيح</label><input type="time" className="input" value={times.check_out_time} onChange={(e) => setTimes({ ...times, check_out_time: e.target.value })} /></div>
          </div>)}
        {act?.accept && <p className="text-xs text-slate-500">القبول يصحح سجل الحضور ويلغي الخصومات المرتبطة ويُسجَّل في سجل التدقيق.</p>}
        <div><label className="label">الملاحظة</label><textarea className="input" rows={3} value={note} onChange={(e) => setNote(e.target.value)} /></div>
        <div className="flex justify-end gap-2"><button className="btn btn-outline" onClick={() => setAct(null)}>إلغاء</button>
          <button className={act?.accept ? 'btn bg-green-600 text-white' : 'btn btn-danger'} onClick={decide}>تأكيد</button></div>
      </Modal>
    </div>
  );
}
