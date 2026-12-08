import { createApi, fetchBaseQuery, BaseQueryFn, FetchArgs, FetchBaseQueryError } from '@reduxjs/toolkit/query/react';
import { logout, setCredentials } from './authSlice';

export const API_URL = import.meta.env.VITE_API_URL || '/api';
export type Params = Record<string, string | number | boolean | undefined>;
export interface Paginated<T> { count: number; next: string | null; previous: string | null; results: T[] }
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Any = any;

const rawBase = fetchBaseQuery({
  baseUrl: API_URL,
  prepareHeaders: (h, { getState }) => {
    const token = (getState() as Any).auth.access;
    if (token) h.set('Authorization', `Bearer ${token}`);
    h.set('Accept-Language', localStorage.getItem('lang') || 'ar');
    return h;
  },
});

/** يعيد المحاولة بعد تجديد access token عند انتهاء صلاحيته (401) */
const baseQuery: BaseQueryFn<string | FetchArgs, unknown, FetchBaseQueryError> = async (args, api, extra) => {
  let res = await rawBase(args, api, extra);
  if (res.error?.status === 401) {
    const refresh = (api.getState() as Any).auth.refresh;
    const r = refresh ? await rawBase({ url: '/auth/refresh/', method: 'POST', body: { refresh } }, api, extra) : null;
    const data = r?.data as { access?: string; refresh?: string } | undefined;
    if (data?.access) {
      api.dispatch(setCredentials({ access: data.access, refresh: data.refresh }));
      res = await rawBase(args, api, extra);
    } else api.dispatch(logout());
  }
  return res;
};

const clean = (p?: Params | void) =>
  Object.fromEntries(Object.entries(p || {}).filter(([, v]) => v !== '' && v !== undefined && v !== null));
const list = (url: string, extra: Params = {}) => (p?: Params | void) => ({ url, params: clean({ ...extra, ...(p || {}) }) });

export const api = createApi({
  reducerPath: 'api',
  baseQuery,
  tagTypes: ['Employee', 'Attendance', 'Shift', 'Device', 'Org', 'ZkImport'],
  endpoints: (b) => ({
    login: b.mutation<{ access: string; refresh: string; user?: Any }, { username: string; password: string }>({
      query: (body) => ({ url: '/auth/login/', method: 'POST', body }),
    }),
    logout: b.mutation<void, { refresh: string }>({ query: (body) => ({ url: '/auth/logout/', method: 'POST', body }) }),

    branches: b.query<Paginated<Any>, Params | void>({ query: list('/branches/', { page_size: 200 }), providesTags: ['Org'] }),
    departments: b.query<Paginated<Any>, Params | void>({ query: list('/departments/', { page_size: 200 }), providesTags: ['Org'] }),
    positions: b.query<Paginated<Any>, Params | void>({ query: list('/positions/', { page_size: 200 }), providesTags: ['Org'] }),

    employees: b.query<Paginated<Any>, Params | void>({ query: list('/employees/'), providesTags: ['Employee'] }),
    employee: b.query<Any, string>({ query: (id) => `/employees/${id}/`, providesTags: ['Employee'] }),
    employeeHistory: b.query<Any, string>({ query: (id) => `/employees/${id}/history/`, providesTags: ['Employee'] }),
    employeeSummary: b.query<Any, string>({ query: (id) => `/employees/${id}/attendance_summary/` }),
    saveEmployee: b.mutation<Any, { id?: string; body: Any }>({
      query: ({ id, body }) => ({ url: id ? `/employees/${id}/` : '/employees/', method: id ? 'PATCH' : 'POST', body }),
      invalidatesTags: ['Employee'],
    }),
    employeeAction: b.mutation<Any, { id: number; action: 'activate' | 'deactivate' | 'transfer'; body?: Any }>({
      query: ({ id, action, body }) => ({ url: `/employees/${id}/${action}/`, method: 'POST', body: body || {} }),
      invalidatesTags: ['Employee'],
    }),

    transactions: b.query<Paginated<Any>, Params | void>({ query: list('/attendance/transactions/'), providesTags: ['Attendance'] }),
    reviewQueue: b.query<Any, Params | void>({ query: list('/attendance/transactions/review_queue/'), providesTags: ['Attendance'] }),
    review: b.mutation<Any, { id: number; body: Any }>({
      query: ({ id, body }) => ({ url: `/attendance/transactions/${id}/review/`, method: 'POST', body }),
      invalidatesTags: ['Attendance'],
    }),
    processAttendance: b.mutation<Any, { date: string; employee?: number }>({
      query: (body) => ({ url: '/attendance/transactions/process/', method: 'POST', body }), invalidatesTags: ['Attendance'],
    }),
    dailySummaries: b.query<Paginated<Any>, Params | void>({ query: list('/attendance/daily-summaries/') }),

    shifts: b.query<Paginated<Any>, Params | void>({ query: list('/shifts/', { page_size: 200 }), providesTags: ['Shift'] }),
    saveShift: b.mutation<Any, { id?: number; body: Any }>({
      query: ({ id, body }) => ({ url: id ? `/shifts/${id}/` : '/shifts/', method: id ? 'PATCH' : 'POST', body }), invalidatesTags: ['Shift'],
    }),
    deleteShift: b.mutation<Any, number>({ query: (id) => ({ url: `/shifts/${id}/`, method: 'DELETE' }), invalidatesTags: ['Shift'] }),

    devices: b.query<Paginated<Any>, Params | void>({ query: list('/devices/', { page_size: 200 }), providesTags: ['Device'] }),
    syncDevice: b.mutation<Any, number>({ query: (id) => ({ url: `/devices/${id}/sync/`, method: 'POST', body: { async: false } }), invalidatesTags: ['Device'] }),
    testDevice: b.mutation<Any, number>({ query: (id) => ({ url: `/devices/${id}/test_connection/`, method: 'POST' }), invalidatesTags: ['Device'] }),
    syncAll: b.mutation<Any, void>({ query: () => ({ url: '/devices/sync_all/', method: 'POST' }), invalidatesTags: ['Device'] }),
    syncLogs: b.query<Paginated<Any>, Params | void>({ query: list('/devices/sync-logs/'), providesTags: ['Device'] }),
    saveDevice: b.mutation<Any, { id?: number; body: Any }>({
      query: ({ id, body }) => ({ url: id ? `/devices/${id}/` : '/devices/', method: id ? 'PATCH' : 'POST', body }), invalidatesTags: ['Device'],
    }),
    pullLogs: b.mutation<Any, { id: number; full?: boolean; mode?: 'new' | 'full' | 'range'; from_date?: string; to_date?: string }>({
      query: ({ id, full, mode, from_date, to_date }) => ({
        url: `/devices/${id}/pull_logs/`, method: 'POST',
        body: mode ? clean({ mode, from_date, to_date }) : { full: full ? 'true' : 'false' },
      }), invalidatesTags: ['Device'],
    }),
    reprocessRange: b.mutation<Any, { id: number; from_date: string; to_date: string }>({
      query: ({ id, ...body }) => ({ url: `/devices/${id}/reprocess-range/`, method: 'POST', body }), invalidatesTags: ['Device', 'Attendance'],
    }),
    pullUsers: b.mutation<Any, number>({
      query: (id) => ({ url: `/devices/${id}/pull_users/`, method: 'POST', body: {} }), invalidatesTags: ['Device', 'Employee'],
    }),
    reconciliationSummary: b.query<Any[], void>({ query: () => '/devices/reconciliation-summary/', providesTags: ['Device'] }),
    deviceReconciliation: b.query<Any, { id: number } & Params>({
      query: ({ id, ...params }) => ({ url: `/devices/${id}/reconciliation/`, params: clean(params) }), providesTags: ['Device'],
    }),
    unmatchedUsers: b.query<Any[], number>({ query: (id) => `/devices/${id}/unmatched/`, providesTags: ['Device'] }),
    matchDeviceUser: b.mutation<Any, { id: number; device_user_id: number; employee_id: number }>({
      query: ({ id, ...body }) => ({ url: `/devices/${id}/match/`, method: 'POST', body }), invalidatesTags: ['Device', 'Employee', 'Attendance'],
    }),
    reprocessDevice: b.mutation<Any, { id: number; device_user_ids?: number[] }>({
      query: ({ id, ...body }) => ({ url: `/devices/${id}/reprocess/`, method: 'POST', body }), invalidatesTags: ['Device', 'Attendance'],
    }),
  }),
});

export const {
  useLoginMutation, useLogoutMutation, useBranchesQuery, useDepartmentsQuery, usePositionsQuery,
  useEmployeesQuery, useEmployeeQuery, useEmployeeHistoryQuery, useEmployeeSummaryQuery, useSaveEmployeeMutation,
  useEmployeeActionMutation, useTransactionsQuery, useReviewQueueQuery, useReviewMutation,
  useProcessAttendanceMutation, useDailySummariesQuery, useShiftsQuery, useSaveShiftMutation, useDeleteShiftMutation,
  useDevicesQuery, useSyncDeviceMutation, useTestDeviceMutation, useSyncAllMutation, useSyncLogsQuery,
  useSaveDeviceMutation, usePullLogsMutation, usePullUsersMutation,
  useReconciliationSummaryQuery, useDeviceReconciliationQuery, useUnmatchedUsersQuery, useMatchDeviceUserMutation, useReprocessDeviceMutation, useReprocessRangeMutation,
} = api;
