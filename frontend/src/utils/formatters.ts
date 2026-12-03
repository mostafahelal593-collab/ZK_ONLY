const STATUS_COLORS: Record<string, string> = {
  present: 'bg-green-100 text-green-800', late: 'bg-yellow-100 text-yellow-800', absent: 'bg-red-100 text-red-800',
  early_departure: 'bg-orange-100 text-orange-800', missing_checkout: 'bg-purple-100 text-purple-800',
  leave: 'bg-blue-100 text-blue-800', holiday: 'bg-slate-100 text-slate-700', day_off: 'bg-slate-100 text-slate-700',
  active: 'bg-green-100 text-green-800', inactive: 'bg-red-100 text-red-800', suspended: 'bg-red-100 text-red-800',
  terminated: 'bg-red-100 text-red-800',
};
export const statusClass = (s?: string) => STATUS_COLORS[(s || '').toLowerCase()] || 'bg-slate-100 text-slate-700';
export const confidenceClass = (c: number) => (c >= 80 ? 'text-green-700' : c >= 60 ? 'text-yellow-700' : 'text-red-700');
export const pct = (v: number | string | null | undefined) => `${Number(v || 0).toFixed(0)}%`;
export const minutes = (m?: number) => { const v = m || 0; return v >= 60 ? `${Math.floor(v / 60)}س ${v % 60}د` : `${v}د`; };
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export const apiError = (e: any): string => {
  const d = e?.data;
  if (!d) return 'تعذر الاتصال بالخادم';
  if (typeof d === 'string') return d.slice(0, 200);
  if (d.detail) return d.detail;
  return Object.entries(d).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(' ') : v}`).join(' | ');
};
