import { Navigate, Route, Routes } from 'react-router-dom';
import { useAuth } from './hooks/useAuth';
import { useRTL } from './hooks/useRTL';
import MainLayout from './layouts/MainLayout';
import AuthLayout from './layouts/AuthLayout';
import LoginPage from './pages/auth/LoginPage';
import DashboardPage from './pages/dashboard/DashboardPage';
import EmployeeListPage from './pages/employees/EmployeeListPage';
import EmployeeFormPage from './pages/employees/EmployeeFormPage';
import EmployeeDetailPage from './pages/employees/EmployeeDetailPage';
import AttendancePage from './pages/attendance/AttendancePage';
import ReviewQueuePage from './pages/attendance/ReviewQueuePage';
import ShiftsPage from './pages/shifts/ShiftsPage';
import DevicesPage from './pages/devices/DevicesPage';
import ReconciliationPage from './pages/devices/ReconciliationPage';
import ReportsPage from './pages/reports/ReportsPage';
import ZkImportPage from './pages/zk-import/ZkImportPage';
import ShiftTypesPage from './pages/schedules/ShiftTypesPage';
import SchedulesPage from './pages/schedules/SchedulesPage';
import AttendanceReportPage from './pages/schedules/AttendanceReportPage';
import LeaveCalendarPage from './pages/leaves/LeaveCalendarPage';
import LeaveRequestsPage from './pages/leaves/LeaveRequestsPage';
import LeaveBalancesPage from './pages/leaves/LeaveBalancesPage';
import PublicHolidaysPage from './pages/leaves/PublicHolidaysPage';

function Protected({ children }: { children: JSX.Element }) {
  const { isAuthenticated } = useAuth();
  return isAuthenticated ? children : <Navigate to="/login" replace />;
}

export default function App() {
  useRTL();
  return (
    <Routes>
      <Route element={<AuthLayout />}>
        <Route path="/login" element={<LoginPage />} />
      </Route>
      <Route element={<Protected><MainLayout /></Protected>}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/employees" element={<EmployeeListPage />} />
        <Route path="/employees/new" element={<EmployeeFormPage />} />
        <Route path="/employees/:id" element={<EmployeeDetailPage />} />
        <Route path="/employees/:id/edit" element={<EmployeeFormPage />} />
        <Route path="/attendance" element={<AttendancePage />} />
        <Route path="/review" element={<ReviewQueuePage />} />
        <Route path="/shifts" element={<ShiftsPage />} />
        <Route path="/devices" element={<DevicesPage />} />
        <Route path="/devices/reconciliation" element={<ReconciliationPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/zk-import" element={<ZkImportPage />} />
        <Route path="/shift-types" element={<ShiftTypesPage />} />
        <Route path="/schedules" element={<SchedulesPage />} />
        <Route path="/attendance-report" element={<AttendanceReportPage />} />
        <Route path="/leave-calendar" element={<LeaveCalendarPage />} />
        <Route path="/leave-requests" element={<LeaveRequestsPage />} />
        <Route path="/leave-balances" element={<LeaveBalancesPage />} />
        <Route path="/public-holidays" element={<PublicHolidaysPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
