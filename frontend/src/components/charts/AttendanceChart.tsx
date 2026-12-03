import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts';

const COLORS = ['#4f46e5', '#7c3aed', '#0ea5e9', '#10b981', '#f59e0b', '#ef4444', '#64748b'];

/** توزيع الحضور حسب الوردية (دائري) */
export default function AttendanceChart({ data }: { data: { name: string; value: number; color?: string }[] }) {
  if (!data.length) return <div className="h-64 flex items-center justify-center text-slate-400">—</div>;
  return (
    <ResponsiveContainer width="100%" height={260}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" innerRadius={55} outerRadius={95} paddingAngle={3}>
          {data.map((d, i) => <Cell key={d.name} fill={d.color || COLORS[i % COLORS.length]} />)}
        </Pie>
        <Tooltip />
        <Legend />
      </PieChart>
    </ResponsiveContainer>
  );
}
