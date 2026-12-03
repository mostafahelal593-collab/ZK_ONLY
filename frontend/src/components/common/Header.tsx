import { useTranslation } from 'react-i18next';
import { Menu, Languages, UserCircle } from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { useRTL } from '@/hooks/useRTL';

export default function Header({ onMenu }: { onMenu: () => void }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const { toggle } = useRTL();
  return (
    <header className="sticky top-0 z-20 bg-white/90 backdrop-blur border-b border-slate-200 px-4 md:px-6 h-16 flex items-center justify-between">
      <button className="lg:hidden p-2 rounded-lg hover:bg-slate-100" onClick={onMenu} aria-label="menu"><Menu /></button>
      <div className="hidden lg:block font-bold text-brand-800">{t('app.title')}</div>
      <div className="flex items-center gap-3">
        <button onClick={toggle} className="btn-outline !py-1.5"><Languages size={16} />{t('common.language')}</button>
        <div className="flex items-center gap-2 text-sm text-slate-600">
          <UserCircle size={22} className="text-brand-600" />
          <span className="hidden sm:inline">{user?.first_name || user?.username}</span>
        </div>
      </div>
    </header>
  );
}
