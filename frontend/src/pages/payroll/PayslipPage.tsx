import { useEffect, useState } from 'react';
import { useParams } from 'react-router-dom';
import { FileDown, Printer } from 'lucide-react';
import { money, payrollApi, type PayItem, type PayrollDetail } from '@/api/hr';
import { downloadFile, MONTHS } from '@/api/schedules';
import { toastErr } from '@/components/common/ui';

export default function PayslipPage() {
  const { employeeId, year, month } = useParams();
  const [p, setP] = useState<PayrollDetail | null>(null);
  const [err, setErr] = useState('');
  useEffect(() => {
    payrollApi.byEmployee(Number(employeeId), Number(year), Number(month))
      .then((d) => payrollApi.payslip(d.id)).then(setP).catch((e) => setErr((e as Error).message));
  }, [employeeId, year, month]);
  if (err) return <div className="card text-red-600">{err}</div>;
  if (!p) return <div className="card">جارِ التحميل…</div>;
  const T = ({ title, list, total, tone }: { title: string; list: PayItem[]; total: string; tone: string }) => (
    <div className="border rounded-xl overflow-hidden">
      <div className={`px-3 py-2 font-bold text-white ${tone}`}>{title}</div>
      <table className="w-full text-sm"><tbody>
        {list.map((i) => <tr key={i.id} className="border-t"><td className="p-2">{i.description || i.item_type_display}</td><td className="p-2 text-end whitespace-nowrap">{money(i.amount)}</td></tr>)}
        <tr className="border-t bg-slate-50 font-bold"><td className="p-2">الإجمالي</td><td className="p-2 text-end">{money(total)}</td></tr>
      </tbody></table>
    </div>
  );
  return (
    <div className="space-y-3">
      <div className="flex gap-2 justify-end print:hidden">
        <button className="btn-outline" onClick={() => window.print()}><Printer size={16} />طباعة</button>
        <button className="btn-primary" onClick={() => downloadFile(`/pdf/payslip/${p.id}/`, `payslip_${p.employee_code}_${p.year}_${p.month}.pdf`).catch(toastErr)}><FileDown size={16} />PDF</button>
      </div>
      <div className="card max-w-4xl mx-auto space-y-4 print:shadow-none print:border-0">
        <div className="flex items-center justify-between border-b-4 border-primary-light pb-3">
          <img src="/logo.png" alt="TARABUT TECH" className="h-16 object-contain" />
          <div className="text-end"><div className="text-xl font-extrabold text-primary">كشف المرتب الشهري</div><div className="text-sm text-slate-500">{MONTHS[p.month - 1]} {p.year}</div></div>
        </div>
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2 text-sm">
          <div><span className="text-slate-500">الاسم: </span><b>{p.employee_name}</b></div>
          <div><span className="text-slate-500">الكود: </span>{p.employee_code}</div>
          <div><span className="text-slate-500">القسم: </span>{p.department_name || '—'}</div>
          <div><span className="text-slate-500">الوظيفة: </span>{p.position_name || '—'}</div>
        </div>
        <div className="grid md:grid-cols-2 gap-4">
          <T title="المستحقات" list={p.earnings || []} total={p.gross_salary} tone="bg-green-700" />
          <T title="الخصومات" list={p.deductions || []} total={p.total_deductions} tone="bg-red-700" />
        </div>
        <div className="rounded-xl bg-primary text-white p-4 flex justify-between items-center">
          <span className="text-lg">صافي المرتب</span><span className="text-4xl font-extrabold">{money(p.net_salary)}</span>
        </div>
        <div className="flex justify-between text-xs text-slate-500">
          <span>الحالة: {p.status_display}</span>
          <span>{p.approved_at ? `اعتُمد في ${new Date(p.approved_at).toLocaleString('ar-EG')} بواسطة ${p.approved_by_name}` : 'غير معتمد بعد'}</span>
        </div>
      </div>
    </div>
  );
}
