import { lazy, Suspense, type ComponentType, type ReactElement } from 'react';
import { createBrowserRouter, Navigate, RouterProvider } from 'react-router-dom';

import { AdminLayout } from '@/admin/AdminLayout';
import { LoginPage } from '@/features/auth/LoginPage';
import { ResetPasswordPage } from '@/features/auth/ResetPasswordPage';
import { MobileLayout } from '@/mobile/MobileLayout';
import { ErrorBoundary } from '@/shared/components/ErrorBoundary';
import { NotFound } from '@/shared/components/NotFound';
import { ProtectedRoute } from '@/shared/components/ProtectedRoute';
import { isDesktopForced, useIsMobile } from '@/shared/lib/useIsMobile';
import { useAuthStore } from '@/shared/store/authStore';

// Har sahifa o'z chunk'iga ajratiladi — admin/mobil kodlari aralashmasin va asosiy bundle kichrayadi
function lz(load: () => Promise<Record<string, unknown>>, name: string) {
  return lazy(async () => {
    const mod = await load();
    return { default: mod[name] as ComponentType };
  });
}

const DashboardPage = lz(() => import('@/admin/DashboardPage'), 'DashboardPage');
const ProductsPage = lz(() => import('@/admin/products/ProductsPage'), 'ProductsPage');
const WarehousePage = lz(() => import('@/admin/warehouse/WarehousePage'), 'WarehousePage');
const ClientsPage = lz(() => import('@/admin/clients/ClientsPage'), 'ClientsPage');
const RoutesPage = lz(() => import('@/admin/routes/RoutesPage'), 'RoutesPage');
const SalesPage = lz(() => import('@/admin/sales/SalesPage'), 'SalesPage');
const OrdersPage = lz(() => import('@/admin/orders/OrdersPage'), 'OrdersPage');
const DayClosePage = lz(() => import('@/admin/dayclose/DayClosePage'), 'DayClosePage');
const ExpensesPage = lz(() => import('@/admin/expenses/ExpensesPage'), 'ExpensesPage');
const StaffPage = lz(() => import('@/admin/staff/StaffPage'), 'StaffPage');
const DistributorsPage = lz(() => import('@/admin/distributors/DistributorsPage'), 'DistributorsPage');
const BranchesPage = lz(() => import('@/admin/branches/BranchesPage'), 'BranchesPage');
const BranchPage = lz(() => import('@/admin/branches/BranchPage'), 'BranchPage');
const BranchPricesPage = lz(() => import('@/admin/branches/BranchPricesPage'), 'BranchPricesPage');
const BranchActivityPage = lz(() => import('@/admin/branches/BranchActivityPage'), 'BranchActivityPage');
const DebtsPage = lz(() => import('@/admin/finance/DebtsPage'), 'DebtsPage');
const FinancePage = lz(() => import('@/admin/finance/FinancePage'), 'FinancePage');
const OcrPage = lz(() => import('@/admin/ocr/OcrPage'), 'OcrPage');
const OpeningBalancesPage = lz(() => import('@/admin/opening-balances/OpeningBalancesPage'), 'OpeningBalancesPage');
const PayrollPage = lz(() => import('@/admin/payroll/PayrollPage'), 'PayrollPage');
const RefDataPage = lz(() => import('@/admin/refdata/RefDataPage'), 'RefDataPage');
const ReportsPage = lz(() => import('@/admin/reports/ReportsPage'), 'ReportsPage');
const SettingsPage = lz(() => import('@/admin/SettingsPage'), 'SettingsPage');
const SystemHealthPage = lz(() => import('@/admin/system/SystemHealthPage'), 'SystemHealthPage');
const AuditLogPage = lz(() => import('@/admin/system/AuditLogPage'), 'AuditLogPage');
const SyncLogPage = lz(() => import('@/admin/system/SyncLogPage'), 'SyncLogPage');
const GuidePage = lz(() => import('@/shared/help/GuidePage'), 'GuidePage');

const DayCloseWizard = lz(() => import('@/mobile/DayCloseWizard'), 'DayCloseWizard');
const MobileAdminDayClose = lz(() => import('@/mobile/admin/MobileAdminDayClose'), 'MobileAdminDayClose');
const MobileAdminDebts = lz(() => import('@/mobile/admin/MobileAdminDebts'), 'MobileAdminDebts');
const MobileAdminExpenses = lz(() => import('@/mobile/admin/MobileAdminExpenses'), 'MobileAdminExpenses');
const MobileAdminHome = lz(() => import('@/mobile/admin/MobileAdminHome'), 'MobileAdminHome');
const MobileAdminReports = lz(() => import('@/mobile/admin/MobileAdminReports'), 'MobileAdminReports');
const MobileAdminSales = lz(() => import('@/mobile/admin/MobileAdminSales'), 'MobileAdminSales');
const MobileHomePage = lz(() => import('@/mobile/MobileHomePage'), 'MobileHomePage');
const MobileReceivePage = lz(() => import('@/mobile/MobileReceivePage'), 'MobileReceivePage');
const MobileStockPage = lz(() => import('@/mobile/MobileStockPage'), 'MobileStockPage');
const WarehouseHomePage = lz(() => import('@/mobile/WarehouseHomePage'), 'WarehouseHomePage');
const MyClientsPage = lz(() => import('@/mobile/MyClientsPage'), 'MyClientsPage');
const MyLoadingPage = lz(() => import('@/mobile/MyLoadingPage'), 'MyLoadingPage');
const MyExpensesPage = lz(() => import('@/mobile/MyExpensesPage'), 'MyExpensesPage');
const MyPayrollPage = lz(() => import('@/mobile/MyPayrollPage'), 'MyPayrollPage');
const MyReportPage = lz(() => import('@/mobile/MyReportPage'), 'MyReportPage');
const MyVanStockPage = lz(() => import('@/mobile/MyVanStockPage'), 'MyVanStockPage');
const MyVisitsPage = lz(() => import('@/mobile/MyVisitsPage'), 'MyVisitsPage');
const MyOrdersPage = lz(() => import('@/mobile/MyOrdersPage'), 'MyOrdersPage');
const NewExpensePage = lz(() => import('@/mobile/NewExpensePage'), 'NewExpensePage');
const NewReturnPage = lz(() => import('@/mobile/NewReturnPage'), 'NewReturnPage');
const NewOrderPage = lz(() => import('@/mobile/NewOrderPage'), 'NewOrderPage');
const NewSalePage = lz(() => import('@/mobile/NewSalePage'), 'NewSalePage');
const ProfilePage = lz(() => import('@/mobile/ProfilePage'), 'ProfilePage');
const ScanInvoicePage = lz(() => import('@/mobile/ScanInvoicePage'), 'ScanInvoicePage');
const SyncPage = lz(() => import('@/mobile/SyncPage'), 'SyncPage');
const MobileOpeningStockPage = lz(() => import('@/mobile/MobileOpeningStockPage'), 'MobileOpeningStockPage');
const OrderTakerHomePage = lz(() => import('@/mobile/OrderTakerHomePage'), 'OrderTakerHomePage');
const WalletPage = lz(() => import('@/mobile/WalletPage'), 'WalletPage');

const FIELD_ROLES = ['DISTRIBUTOR', 'WAREHOUSE', 'ORDER_TAKER'];
const ADMIN_ROLES = ['SUPER_ADMIN', 'MANAGER', 'BRANCH_MANAGER', 'ACCOUNTANT'];

function HomeRedirect(): ReactElement {
  const role = useAuthStore((s) => s.user?.role);
  const isMobile = useIsMobile();
  if (role == null) return <Navigate to="/login" replace />;
  if (FIELD_ROLES.includes(role)) return <Navigate to="/m" replace />;
  // admin: telefonda mobil, kompyuterda desktop (foydalanuvchi majburlamasa)
  const wantMobile = isMobile && !isDesktopForced();
  return <Navigate to={wantMobile ? '/m' : '/admin'} replace />;
}

function MobileHome(): ReactElement {
  const role = useAuthStore((s) => s.user?.role);
  if (role === 'WAREHOUSE') return <WarehouseHomePage />;
  if (role === 'ORDER_TAKER') return <OrderTakerHomePage />;
  if (role != null && ADMIN_ROLES.includes(role)) return <MobileAdminHome />;
  return <MobileHomePage />;
}

// recharts og'ir — faqat kerak bo'lganda yuklanadi (mobil bundle'ga tushmaydi)
const DistributorCardPage = lazy(() =>
  import('@/admin/distributors/DistributorCardPage').then((m) => ({
    default: m.DistributorCardPage,
  })),
);

function Lazy({ children }: { children: ReactElement }): ReactElement {
  return (
    <ErrorBoundary variant="page">
      <Suspense fallback={<p className="p-6 text-gray-500">Yuklanmoqda…</p>}>
        {children}
      </Suspense>
    </ErrorBoundary>
  );
}

const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> },
  { path: '/reset-password', element: <ResetPasswordPage /> },
  {
    path: '/',
    element: (
      <ProtectedRoute>
        <HomeRedirect />
      </ProtectedRoute>
    ),
  },
  {
    path: '/admin',
    element: (
      <ProtectedRoute
        roles={['SUPER_ADMIN', 'MANAGER', 'BRANCH_MANAGER', 'WAREHOUSE', 'ACCOUNTANT']}
      >
        <AdminLayout />
      </ProtectedRoute>
    ),
    children: [
      { index: true, element: <Lazy><DashboardPage /></Lazy> },
      { path: 'products', element: <Lazy><ProductsPage /></Lazy> },
      { path: 'warehouse', element: <Lazy><WarehousePage /></Lazy> },
      { path: 'branches', element: <Lazy><BranchesPage /></Lazy> },
      { path: 'branches/:id', element: <Lazy><BranchPage /></Lazy> },
      { path: 'branches/:id/prices', element: <Lazy><BranchPricesPage /></Lazy> },
      { path: 'branches/:id/:kind', element: <Lazy><BranchActivityPage /></Lazy> },
      { path: 'clients', element: <Lazy><ClientsPage /></Lazy> },
      { path: 'routes', element: <Lazy><RoutesPage /></Lazy> },
      { path: 'sales', element: <Lazy><SalesPage /></Lazy> },
      { path: 'orders', element: <Lazy><OrdersPage /></Lazy> },
      { path: 'day-close', element: <Lazy><DayClosePage /></Lazy> },
      { path: 'expenses', element: <Lazy><ExpensesPage /></Lazy> },
      { path: 'debts', element: <Lazy><DebtsPage /></Lazy> },
      { path: 'finance', element: <Lazy><FinancePage /></Lazy> },
      { path: 'staff', element: <Lazy><StaffPage /></Lazy> },
      {
        path: 'opening-balances',
        element: (
          <Lazy>
            <OpeningBalancesPage />
          </Lazy>
        ),
      },
      { path: 'distributors', element: <Lazy><DistributorsPage /></Lazy> },
      {
        path: 'distributors/:id',
        element: (
          <Lazy>
            <DistributorCardPage />
          </Lazy>
        ),
      },
      { path: 'payroll', element: <Lazy><PayrollPage /></Lazy> },
      { path: 'reports', element: <Lazy><ReportsPage /></Lazy> },
      { path: 'ocr', element: <Lazy><OcrPage /></Lazy> },
      { path: 'system', element: <Lazy><SystemHealthPage /></Lazy> },
      { path: 'audit', element: <Lazy><AuditLogPage /></Lazy> },
      { path: 'sync-log', element: <Lazy><SyncLogPage /></Lazy> },
      { path: 'refdata', element: <Lazy><RefDataPage /></Lazy> },
      { path: 'settings', element: <Lazy><SettingsPage /></Lazy> },
      { path: 'help', element: <Lazy><GuidePage /></Lazy> },
    ],
  },
  {
    path: '/m',
    element: (
      <ProtectedRoute
        roles={[
          'DISTRIBUTOR', 'WAREHOUSE', 'ORDER_TAKER', 'SUPER_ADMIN', 'MANAGER',
          'BRANCH_MANAGER', 'ACCOUNTANT',
        ]}
      >
        <MobileLayout />
      </ProtectedRoute>
    ),
    children: [
      { index: true, element: <Lazy><MobileHome /></Lazy> },
      { path: 'a/expenses', element: <Lazy><MobileAdminExpenses /></Lazy> },
      { path: 'a/dayclose', element: <Lazy><MobileAdminDayClose /></Lazy> },
      { path: 'a/reports', element: <Lazy><MobileAdminReports /></Lazy> },
      { path: 'a/sales', element: <Lazy><MobileAdminSales /></Lazy> },
      { path: 'a/debts', element: <Lazy><MobileAdminDebts /></Lazy> },
      { path: 'receive', element: <Lazy><MobileReceivePage /></Lazy> },
      { path: 'stock', element: <Lazy><MobileStockPage /></Lazy> },
      { path: 'opening-stock', element: <Lazy><MobileOpeningStockPage /></Lazy> },
      { path: 'loading', element: <Lazy><MyLoadingPage /></Lazy> },
      { path: 'orders', element: <Lazy><MyOrdersPage /></Lazy> },
      { path: 'order/new', element: <Lazy><NewOrderPage /></Lazy> },
      { path: 'sale', element: <Lazy><NewSalePage /></Lazy> },
      { path: 'sale/new', element: <Lazy><NewSalePage /></Lazy> },
      { path: 'wallet', element: <Lazy><WalletPage /></Lazy> },
      { path: 'expenses', element: <Lazy><MyExpensesPage /></Lazy> },
      { path: 'expense/new', element: <Lazy><NewExpensePage /></Lazy> },
      { path: 'return/new', element: <Lazy><NewReturnPage /></Lazy> },
      { path: 'payroll', element: <Lazy><MyPayrollPage /></Lazy> },
      { path: 'report', element: <Lazy><MyReportPage /></Lazy> },
      { path: 'debts', element: <Navigate to="/m/clients" replace /> },
      { path: 'clients', element: <Lazy><MyClientsPage /></Lazy> },
      { path: 'van', element: <Lazy><MyVanStockPage /></Lazy> },
      { path: 'visits', element: <Lazy><MyVisitsPage /></Lazy> },
      { path: 'close', element: <Lazy><DayCloseWizard /></Lazy> },
      { path: 'scan', element: <Lazy><ScanInvoicePage /></Lazy> },
      { path: 'sync', element: <Lazy><SyncPage /></Lazy> },
      { path: 'profile', element: <Lazy><ProfilePage /></Lazy> },
      { path: 'help', element: <Lazy><GuidePage /></Lazy> },
    ],
  },
  { path: '*', element: <NotFound /> },
]);

export function AppRouter(): ReactElement {
  return <RouterProvider router={router} />;
}
