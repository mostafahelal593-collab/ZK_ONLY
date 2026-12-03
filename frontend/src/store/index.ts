import { configureStore } from '@reduxjs/toolkit';
import auth from './authSlice';
import { api } from './api';

export const store = configureStore({
  reducer: { auth, [api.reducerPath]: api.reducer },
  middleware: (g) => g().concat(api.middleware),
});
export type RootState = ReturnType<typeof store.getState>;
export type AppDispatch = typeof store.dispatch;
