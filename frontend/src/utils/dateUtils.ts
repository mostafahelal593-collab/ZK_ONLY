import { format, parseISO, subDays } from 'date-fns';
import { formatInTimeZone } from 'date-fns-tz';

export const TZ = 'Africa/Cairo';
export const today = () => format(new Date(), 'yyyy-MM-dd');
export const daysAgo = (n: number) => format(subDays(new Date(), n), 'yyyy-MM-dd');
export const fmtTime = (v?: string | null) => (v ? formatInTimeZone(parseISO(v), TZ, 'HH:mm') : '—');
export const fmtDateTime = (v?: string | null) => (v ? formatInTimeZone(parseISO(v), TZ, 'yyyy-MM-dd HH:mm') : '—');
