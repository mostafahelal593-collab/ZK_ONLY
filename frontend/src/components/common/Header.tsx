import { useTranslation } from 'react-i18next';
import { Menu, Languages, UserCircle } from 'lucide-react';
import { useAuth } from '@/hooks/useAuth';
import { useRTL } from '@/hooks/useRTL';

export default function Header({ onMenu }: { onMenu: () => void }) {
  const { t } = useTranslation();
  const { user } = useAuth();
  const { toggle } = useRTL();
  return (
    <header className="sticky top-0 z-20 bg-primary text-white border-b-2 border-primary-light shadow px-4 md:px-6 h-16 flex items-center justify-between">
      <button className="lg:hidden p-2 rounded-lg hover:bg-primary-light/40" onClick={onMenu} aria-label="menu"><Menu /></button>
      <div className="hidden lg:block font-bold text-white">TARABUT TECH <span className="text-accent mx-1">|</span> {t('app.title')}</div>
      <div className="flex items-center gap-3">
        <button onClick={toggle} className="btn !py-1.5 bg-primary-light text-white hover:bg-accent"><Languages size={16} />{t('common.language')}</button>
        <div className="flex items-center gap-2 text-sm text-blue-100">
          <UserCircle size={22} className="text-accent" />
          <span className="hidden sm:inline">{user?.first_name || user?.username}</span>
        </div>
      </div>
    </header>
  );
}
