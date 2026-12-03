import type { LucideIcon } from 'lucide-react';
import clsx from 'clsx';

interface Props { title: string; value: number | string; icon: LucideIcon; color?: string; hint?: string }

export default function KPICard({ title, value, icon: Icon, color = 'from-indigo-500 to-violet-600', hint }: Props) {
  return (
    <div className="card flex items-center gap-4">
      <div className={clsx('p-3 rounded-xl text-white bg-gradient-to-br', color)}><Icon size={24} /></div>
      <div>
        <div className="text-sm text-slate-500">{title}</div>
        <div className="text-2xl font-extrabold text-slate-800">{value}</div>
        {hint && <div className="text-xs text-slate-400">{hint}</div>}
      </div>
    </div>
  );
}
