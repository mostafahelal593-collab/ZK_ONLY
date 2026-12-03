import { useTranslation } from 'react-i18next';

export default function LoadingSpinner({ label }: { label?: string }) {
  const { t } = useTranslation();
  return (
    <div className="flex flex-col items-center justify-center py-10 gap-3 text-slate-500">
      <div className="h-10 w-10 rounded-full border-4 border-indigo-200 border-t-violet-600 animate-spin" />
      <span className="text-sm">{label || t('common.loading')}</span>
    </div>
  );
}
