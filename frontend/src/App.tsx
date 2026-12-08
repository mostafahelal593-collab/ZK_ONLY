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
import DeductionPoliciesPage from './pages/hr/DeductionPoliciesPage';
import DeductionApprovalsPage from './pages/hr/DeductionApprovalsPage';
import PermissionsPage from './pages/hr/PermissionsPage';
import PermissionSettingsPage from './pages/hr/PermissionSettingsPage';
import PayrollPage from './pages/payroll/PayrollPage';
import PayrollDetailPage from './pages/payroll/PayrollDetailPage';
import SalaryStructuresPage from './pages/payroll/SalaryStructuresPage';
import AdvancesPage from './pages/payroll/AdvancesPage';
import PayslipPage from './pages/payroll/PayslipPage';
import MyAttendancePage from './pages/portal/MyAttendancePage';
import ObjectionsPage from './pages/portal/ObjectionsPage';
import ObjectionReviewsPage from './pages/portal/ObjectionReviewsPage';
import AdminDashboardPage from './pages/dashboard/AdminDashboardPage';
import BranchesPage from './pages/branches/BranchesPage';
import ImportEmployeesPage from './pages/system/ImportEmployeesPage';
import AuditLogPage from './pages/system/AuditLogPage';
import BackupPage from './pages/system/BackupPage';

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
        <Route path="/deduction-policies" element={<DeductionPoliciesPage />} />
        <Route path="/deduction-approvals" element={<DeductionApprovalsPage />} />
        <Route path="/leaves" element={<PermissionsPage />} />
        <Route path="/leave-settings" element={<PermissionSettingsPage />} />
        <Route path="/payroll" element={<PayrollPage />} />
        <Route path="/payroll/:payrollId" element={<PayrollDetailPage />} />
        <Route path="/salary-structures" element={<SalaryStructuresPage />} />
        <Route path="/advances" element={<AdvancesPage />} />
        <Route path="/payslip/:employeeId/:year/:month" element={<PayslipPage />} />
        <Route path="/my-attendance" element={<MyAttendancePage />} />
        <Route path="/objections" element={<ObjectionsPage />} />
        <Route path="/objection-reviews" element={<ObjectionReviewsPage />} />
        <Route path="/dashboard" element={<AdminDashboardPage />} />
        <Route path="/branches" element={<BranchesPage />} />
        <Route path="/import-employees" element={<ImportEmployeesPage />} />
        <Route path="/audit-log" element={<AuditLogPage />} />
        <Route path="/backup" element={<BackupPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
