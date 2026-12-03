import { NavLink } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import clsx from 'clsx';
import { LayoutDashboard, Users, CalendarCheck, ClipboardCheck, Clock, Fingerprint, BarChart3, LogOut, X, HeartPulse } from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';

const links = [
  { to: '/', key: 'dashboard', icon: LayoutDashboard },
  { to: '/employees', key: 'employees', icon: Users },
  { to: '/attendance', key: 'attendance', icon: CalendarCheck },
  { to: '/review', key: 'review', icon: ClipboardCheck },
  { to: '/shifts', key: 'shifts', icon: Clock },
  { to: '/devices', key: 'devices', icon: Fingerprint },
  { to: '/reports', key: 'reports', icon: BarChart3 },
];

export default function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const { logout } = useAuth();
  return (
    <>
      {open && <div className="fixed inset-0 bg-black/40 z-30 lg:hidden" onClick={onClose} />}
      <aside
        className={clsx(
          'fixed lg:sticky top-0 z-40 h-screen w-64 shrink-0 bg-brand-gradient text-white flex flex-col transition-transform',
          'start-0 lg:translate-x-0',
          open ? 'translate-x-0' : 'ltr:-translate-x-full rtl:translate-x-full',
        )}
      >
        <div className="flex items-center justify-between p-5 border-b border-white/10">
          <div className="flex items-center gap-2">
            <div className="bg-white/15 p-2 rounded-xl"><HeartPulse size={22} /></div>
            <div>
              <div className="font-bold leading-tight">{t('app.title')}</div>
              <div className="text-xs text-indigo-200">{t('app.subtitle')}</div>
            </div>
          </div>
          <button className="lg:hidden" onClick={onClose} aria-label="close"><X size={20} /></button>
        </div>
        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {links.map(({ to, key, icon: Icon }) => (
            <NavLink
              key={to} to={to} end={to === '/'} onClick={onClose}
              className={({ isActive }) => clsx(
                'flex items-center gap-3 px-4 py-2.5 rounded-xl text-sm font-semibold transition',
                isActive ? 'bg-white text-brand-800 shadow' : 'text-indigo-100 hover:bg-white/10',
              )}
            >
              <Icon size={18} /> {t(`nav.${key}`)}
            </NavLink>
          ))}
        </nav>
        <button onClick={logout} className="m-3 flex items-center gap-3 px-4 py-2.5 rounded-xl text-sm text-indigo-100 hover:bg-white/10">
          <LogOut size={18} /> {t('nav.logout')}
        </button>
      </aside>
    </>
  );
}
