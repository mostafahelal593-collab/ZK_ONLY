import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useTranslation } from 'react-i18next';

export interface BranchRow { name: string; present: number; late: number; absent: number }

/** مقارنة الحضور بين الفروع */
export default function BranchComparisonChart({ data }: { data: BranchRow[] }) {
  const { t } = useTranslation();
  if (!data.length) return <div className="h-64 flex items-center justify-center text-slate-400">—</div>;
  return (
    <ResponsiveContainer width="100%" height={260}>
      <BarChart data={data}>
        <CartesianGrid strokeDasharray="3 3" />
        <XAxis dataKey="name" tick={{ fontSize: 12 }} />
        <YAxis allowDecimals={false} orientation="right" />
        <Tooltip />
        <Legend />
        <Bar dataKey="present" name={t('status.present')} fill="#10b981" radius={[4, 4, 0, 0]} />
        <Bar dataKey="late" name={t('status.late')} fill="#f59e0b" radius={[4, 4, 0, 0]} />
        <Bar dataKey="absent" name={t('status.absent')} fill="#ef4444" radius={[4, 4, 0, 0]} />
      </BarChart>
    </ResponsiveContainer>
  );
}
