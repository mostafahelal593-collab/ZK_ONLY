import { NavLink } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import clsx from 'clsx';
import { LayoutDashboard, Users, CalendarCheck, ClipboardCheck, Clock, Fingerprint, BarChart3, LogOut, X, DatabaseZap, ListChecks, Timer, CalendarDays, Calculator, CalendarRange, FileText, Wallet, CalendarHeart, Gauge, Scale, BadgeCheck, Hourglass, Settings2, Banknote, Layers, Coins, UserCircle, MessageSquareWarning, Gavel, Building2, FileSpreadsheet, ShieldCheck, DatabaseBackup } from 'lucide-react';
import BrandLogo from './BrandLogo';
import { useAuth } from '@/hooks/useAuth';

// رؤساء الأقسام (dept_manager) يرون قسمهم فقط — التصفية الفعلية في الخادم
const SCHEDULE_ROLES = ['super_admin', 'hr_manager', 'hr_employee', 'dept_manager'];

const HR = ['super_admin', 'hr_manager', 'hr_employee'];
const ADMIN = ['super_admin', 'hr_manager'];

const links: { to: string; key: string; icon: typeof Users; roles?: string[] }[] = [
  { to: '/', key: 'dashboard', icon: LayoutDashboard },
  { to: '/dashboard', key: 'adminDashboard', icon: Gauge, roles: HR },
  { to: '/my-attendance', key: 'myAttendance', icon: UserCircle },
  { to: '/objections', key: 'objections', icon: MessageSquareWarning },
  { to: '/leaves', key: 'permissions', icon: Hourglass },
  { to: '/employees', key: 'employees', icon: Users },
  { to: '/attendance', key: 'attendance', icon: CalendarCheck },
  { to: '/review', key: 'review', icon: ClipboardCheck },
  { to: '/shifts', key: 'shifts', icon: Clock },
  { to: '/devices', key: 'devices', icon: Fingerprint },
  { to: '/devices/reconciliation', key: 'reconciliation', icon: ListChecks, roles: ['super_admin', 'hr_manager', 'it_admin', 'hr_employee'] },
  { to: '/reports', key: 'reports', icon: BarChart3 },
  { to: '/shift-types', key: 'shiftTypes', icon: Timer, roles: SCHEDULE_ROLES },
  { to: '/schedules', key: 'schedules', icon: CalendarDays, roles: SCHEDULE_ROLES },
  { to: '/attendance-report', key: 'attendanceReport', icon: Calculator, roles: SCHEDULE_ROLES },
  { to: '/leave-calendar', key: 'leaveCalendar', icon: CalendarRange },
  { to: '/leave-requests', key: 'leaveRequests', icon: FileText },
  { to: '/leave-balances', key: 'leaveBalances', icon: Wallet },
  { to: '/public-holidays', key: 'publicHolidays', icon: CalendarHeart, roles: ['super_admin', 'hr_manager'] },
  { to: '/objection-reviews', key: 'objectionReviews', icon: Gavel, roles: HR },
  { to: '/deduction-policies', key: 'deductionPolicies', icon: Scale, roles: HR },
  { to: '/deduction-approvals', key: 'deductionApprovals', icon: BadgeCheck, roles: HR },
  { to: '/leave-settings', key: 'leaveSettings', icon: Settings2, roles: ADMIN },
  { to: '/payroll', key: 'payroll', icon: Banknote, roles: HR },
  { to: '/salary-structures', key: 'salaryStructures', icon: Layers, roles: HR },
  { to: '/advances', key: 'advances', icon: Coins, roles: HR },
  { to: '/branches', key: 'branches', icon: Building2, roles: HR },
  { to: '/import-employees', key: 'importEmployees', icon: FileSpreadsheet, roles: ADMIN },
  { to: '/audit-log', key: 'auditLog', icon: ShieldCheck, roles: ADMIN },
  { to: '/backup', key: 'backup', icon: DatabaseBackup, roles: ['super_admin', 'it_admin'] },
  { to: '/zk-import', key: 'zkImport', icon: DatabaseZap, roles: ['super_admin', 'hr_manager', 'it_admin'] },
];

export default function Sidebar({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation();
  const { logout, user } = useAuth();
  const visible = links.filter((l) => !l.roles || user?.is_superuser || l.roles.includes(user?.role || ''));
  return (
    <>
      {open && <div className="fixed inset-0 bg-black/40 z-30 lg:hidden" onClick={onClose} />}
      <aside
        className={clsx(
          'fixed lg:sticky top-0 z-40 h-screen w-64 shrink-0 bg-primary text-white flex flex-col border-e-4 border-primary-light transition-transform',
          'start-0 lg:!translate-x-0',
          open ? 'translate-x-0' : 'ltr:-translate-x-full rtl:translate-x-full',
        )}
      >
        <div className="flex items-center justify-between p-5 border-b border-primary-light/40">
          <div>
            <BrandLogo size="sm" framed />
            <div className="text-xs text-blue-200 mt-2">{t('app.title')}</div>
          </div>
          <button className="lg:hidden" onClick={onClose} aria-label="close"><X size={20} /></button>
        </div>
        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {visible.map(({ to, key, icon: Icon }) => (
            <NavLink
              key={to} to={to} end={to === '/' || to === '/devices' || to === '/payroll'} onClick={onClose}
              className={({ isActive }) => clsx(
                'flex items-center gap-3 px-4 py-2.5 rounded-xl text-sm font-semibold transition',
                isActive ? 'bg-accent text-white shadow' : 'text-blue-100 hover:bg-primary-light/30',
              )}
            >
              <Icon size={18} /> {t(`nav.${key}`)}
            </NavLink>
          ))}
        </nav>
        <button onClick={logout} className="m-3 flex items-center gap-3 px-4 py-2.5 rounded-xl text-sm text-blue-100 hover:bg-primary-light/30">
          <LogOut size={18} /> {t('nav.logout')}
        </button>
      </aside>
    </>
  );
}
