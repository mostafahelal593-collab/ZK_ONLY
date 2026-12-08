/** مكونات واجهة مشتركة صغيرة: نافذة، شارة حالة، بطاقة رقم، منتقي شهر، قائمة أقسام/فروع. */
import { useEffect, useState, type ReactNode } from 'react';
import { X } from 'lucide-react';
import toast from 'react-hot-toast';
import clsx from 'clsx';
import { schedulesApi, MONTHS, type Dept } from '@/api/schedules';
import { orgApi, rows, type BranchOpt } from '@/api/hr';

export const toastErr = (e: unknown) => toast.error((e as Error).message || 'حدث خطأ');

export function Modal({ open, title, onClose, children, wide }: { open: boolean; title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 bg-black/40 flex items-start justify-center p-4 overflow-y-auto" onClick={onClose}>
      <div className={clsx('bg-white rounded-2xl shadow-xl w-full mt-8', wide ? 'max-w-4xl' : 'max-w-lg')} onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-5 py-3 border-b">
          <h3 className="font-bold text-brand-900">{title}</h3>
          <button onClick={onClose} aria-label="close"><X size={18} /></button>
        </div>
        <div className="p-5 space-y-3">{children}</div>
      </div>
    </div>
  );
}

const COLORS: Record<string, string> = {
  pending: 'bg-amber-100 text-amber-800', pending_approval: 'bg-amber-100 text-amber-800', pending_review: 'bg-purple-100 text-purple-800',
  approved: 'bg-green-100 text-green-800', accepted: 'bg-green-100 text-green-800', active: 'bg-blue-100 text-blue-800',
  rejected: 'bg-red-100 text-red-800', cancelled: 'bg-slate-200 text-slate-600', locked: 'bg-slate-800 text-white',
  calculated: 'bg-sky-100 text-sky-800', completed: 'bg-green-100 text-green-800', draft: 'bg-slate-100 text-slate-700',
  paid: 'bg-green-100 text-green-800', deducted: 'bg-green-100 text-green-800', due: 'bg-amber-100 text-amber-800',
};
export const Badge = ({ status, label }: { status: string; label?: string }) =>
  <span className={clsx('badge', COLORS[status] || 'bg-slate-100 text-slate-700')}>{label || status}</span>;

export function Stat({ label, value, tone = 'primary', icon }: { label: string; value: ReactNode; tone?: 'primary' | 'green' | 'red' | 'amber' | 'accent'; icon?: ReactNode }) {
  const tones = { primary: 'border-primary text-primary', green: 'border-green-500 text-green-700', red: 'border-red-500 text-red-700', amber: 'border-amber-500 text-amber-700', accent: 'border-accent text-primary-light' };
  return (
    <div className={clsx('card border-s-4 flex items-center justify-between', tones[tone])}>
      <div><div className="text-xs text-slate-500">{label}</div><div className="text-2xl font-extrabold mt-1">{value}</div></div>
      {icon && <div className="opacity-60">{icon}</div>}
    </div>
  );
}

export function MonthPicker({ year, month, onChange }: { year: number; month: number; onChange: (y: number, m: number) => void }) {
  return (
    <div className="flex gap-2">
      <select className="input w-32" value={month} onChange={(e) => onChange(year, Number(e.target.value))}>
        {MONTHS.map((n, i) => <option key={i} value={i + 1}>{n}</option>)}
      </select>
      <input type="number" className="input w-24" value={year} onChange={(e) => onChange(Number(e.target.value) || year, month)} />
    </div>
  );
}

export function useDepts() {
  const [d, setD] = useState<Dept[]>([]);
  useEffect(() => { schedulesApi.departments().then(setD).catch(() => undefined); }, []);
  return d;
}
export function useBranches() {
  const [b, setB] = useState<BranchOpt[]>([]);
  useEffect(() => { orgApi.branches().then((x) => setB(rows(x))).catch(() => undefined); }, []);
  return b;
}

export function DeptSelect({ value, onChange, all = 'كل الأقسام' }: { value: number | ''; onChange: (v: number | '') => void; all?: string }) {
  const depts = useDepts();
  return (
    <select className="input w-44" value={value} onChange={(e) => onChange(e.target.value ? Number(e.target.value) : '')}>
      <option value="">{all}</option>{depts.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
    </select>
  );
}

export const Empty = ({ cols, text = 'لا توجد بيانات' }: { cols: number; text?: string }) =>
  <tr><td colSpan={cols} className="p-6 text-center text-slate-400">{text}</td></tr>;

export const Th = ({ children }: { children?: ReactNode }) => <th className="p-2 text-start whitespace-nowrap">{children}</th>;
export const now = () => { const d = new Date(); return { y: d.getFullYear(), m: d.getMonth() + 1 }; };
