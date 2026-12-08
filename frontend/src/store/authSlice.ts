import { createSlice, PayloadAction } from '@reduxjs/toolkit';

export interface User { id?: number; username: string; first_name?: string; last_name?: string; role?: string; is_superuser?: boolean }
interface AuthState { access: string | null; refresh: string | null; user: User | null }

const initialState: AuthState = {
  access: localStorage.getItem('access'),
  refresh: localStorage.getItem('refresh'),
  user: JSON.parse(localStorage.getItem('user') || 'null'),
};

const authSlice = createSlice({
  name: 'auth',
  initialState,
  reducers: {
    setCredentials(state, a: PayloadAction<{ access: string; refresh?: string; user?: User | null }>) {
      state.access = a.payload.access;
      localStorage.setItem('access', a.payload.access);
      if (a.payload.refresh) { state.refresh = a.payload.refresh; localStorage.setItem('refresh', a.payload.refresh); }
      if (a.payload.user !== undefined) { state.user = a.payload.user; localStorage.setItem('user', JSON.stringify(a.payload.user)); }
    },
    logout(state) {
      state.access = null; state.refresh = null; state.user = null;
      ['access', 'refresh', 'user'].forEach((k) => localStorage.removeItem(k));
    },
  },
});
export const { setCredentials, logout } = authSlice.actions;
export default authSlice.reducer;
