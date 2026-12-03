import { useForm } from 'react-hook-form';
import { useDispatch } from 'react-redux';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import toast from 'react-hot-toast';
import { Lock, User } from 'lucide-react';
import BrandLogo from '@/components/common/BrandLogo';
import { useLoginMutation } from '@/store/api';
import { setCredentials } from '@/store/authSlice';
import { apiError } from '@/utils/formatters';

export default function LoginPage() {
  const { t } = useTranslation();
  const dispatch = useDispatch();
  const navigate = useNavigate();
  const [login, { isLoading }] = useLoginMutation();
  const { register, handleSubmit, formState: { errors } } = useForm<{ username: string; password: string }>();

  const onSubmit = handleSubmit(async (v) => {
    try {
      const res = await login(v).unwrap();
      dispatch(setCredentials({ access: res.access, refresh: res.refresh, user: res.user || { username: v.username } }));
      toast.success(t('auth.welcome'));
      navigate('/');
    } catch (e) {
      toast.error((e as { status?: number })?.status === 401 ? t('auth.invalid') : apiError(e));
    }
  });

  return (
    <div className="w-full max-w-md bg-white rounded-3xl shadow-2xl p-8">
      <div className="text-center mb-8">
        <div className="flex justify-center mb-4"><BrandLogo size="lg" /></div>
        <div className="h-1 w-16 mx-auto rounded-full bg-accent mb-4" />
        <h1 className="text-2xl font-extrabold text-primary">{t('app.title')}</h1>
        <p className="text-slate-500">{t('app.subtitle')}</p>
      </div>
      <form onSubmit={onSubmit} className="space-y-4">
        <div>
          <label className="label">{t('auth.username')}</label>
          <div className="relative">
            <User size={16} className="absolute top-3 start-3 text-slate-400" />
            <input className="input ps-9" autoComplete="username" {...register('username', { required: true })} />
          </div>
          {errors.username && <span className="text-xs text-red-600">*</span>}
        </div>
        <div>
          <label className="label">{t('auth.password')}</label>
          <div className="relative">
            <Lock size={16} className="absolute top-3 start-3 text-slate-400" />
            <input type="password" className="input ps-9" autoComplete="current-password" {...register('password', { required: true })} />
          </div>
          {errors.password && <span className="text-xs text-red-600">*</span>}
        </div>
        <button type="submit" className="btn-primary w-full justify-center !py-3" disabled={isLoading}>
          {isLoading ? t('common.loading') : t('auth.login')}
        </button>
      </form>
      <p className="text-center text-xs text-slate-400 mt-6">TARABUT TECH — IT Solutions &amp; System Integration</p>
    </div>
  );
}
