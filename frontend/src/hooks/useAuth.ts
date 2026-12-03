import { useDispatch, useSelector } from 'react-redux';
import type { RootState } from '@/store';
import { logout as logoutAction } from '@/store/authSlice';
import { useLogoutMutation } from '@/store/api';

export function useAuth() {
  const dispatch = useDispatch();
  const { access, refresh, user } = useSelector((s: RootState) => s.auth);
  const [logoutApi] = useLogoutMutation();
  const logout = async () => {
    try { if (refresh) await logoutApi({ refresh }).unwrap(); } catch { /* الخادم غير متاح: نكمل الخروج محلياً */ }
    dispatch(logoutAction());
  };
  return { isAuthenticated: !!access, user, logout };
}
