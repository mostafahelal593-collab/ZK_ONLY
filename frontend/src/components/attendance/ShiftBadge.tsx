interface Props { name?: string | null; color?: string | null }

export default function ShiftBadge({ name, color }: Props) {
  if (!name) return <span className="badge bg-slate-100 text-slate-500">—</span>;
  const c = color || '#6366f1';
  return (
    <span className="badge border" style={{ backgroundColor: `${c}22`, color: c, borderColor: `${c}55` }}>{name}</span>
  );
}
