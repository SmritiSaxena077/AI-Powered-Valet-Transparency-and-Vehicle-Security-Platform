import React from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { useAuth } from './context/AuthContext';

// Layout
import DashboardLayout from './layouts/DashboardLayout';

// Public Pages
import LandingPage from './pages/LandingPage';
import AboutPage from './pages/AboutPage';
import FeaturesPage from './pages/FeaturesPage';
import LoginPage from './pages/LoginPage';
import RegisterPage from './pages/RegisterPage';

// Customer Pages
import CustomerDashboard from './pages/customer/CustomerDashboard';
import MyVehicles from './pages/customer/MyVehicles';
import BookValet from './pages/customer/BookValet';
import DigitalTicket from './pages/customer/DigitalTicket';
import LiveTracking from './pages/customer/LiveTracking';
import InspectionReport from './pages/customer/InspectionReport';
import ParkingHistory from './pages/customer/ParkingHistory';
import CustomerNotifications from './pages/customer/CustomerNotifications';

// Staff Pages
import StaffDashboard from './pages/staff/StaffDashboard';
import IncomingVehicles from './pages/staff/IncomingVehicles';
import CheckInWizard from './pages/staff/CheckInWizard';
import CheckOutWizard from './pages/staff/CheckOutWizard';
import ParkingAllocation from './pages/staff/ParkingAllocation';
import RetrievalQueue from './pages/staff/RetrievalQueue';
import GPSMonitoring from './pages/staff/GPSMonitoring';

// Admin Pages
import AdminDashboard from './pages/admin/AdminDashboard';
import AIAnalytics from './pages/admin/AIAnalytics';
import SecurityAlerts from './pages/admin/SecurityAlerts';
import StaffManagement from './pages/admin/StaffManagement';
import CustomerManagement from './pages/admin/CustomerManagement';
import ParkingManagement from './pages/admin/ParkingManagement';
import Reports from './pages/admin/Reports';

// Role-Guarded Route wrapper
const ProtectedRoute = ({ children, allowedRoles }) => {
  const { isAuthenticated, role } = useAuth();

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRoles && !allowedRoles.includes(role)) {
    // Redirect to respective default dashboard
    if (role === 'admin') return <Navigate to="/admin/dashboard" replace />;
    if (role === 'valet_staff') return <Navigate to="/staff/dashboard" replace />;
    return <Navigate to="/customer/dashboard" replace />;
  }

  return children;
};

function App() {
  return (
    <Routes>
      {/* Public Pages */}
      <Route path="/" element={<LandingPage />} />
      <Route path="/about" element={<AboutPage />} />
      <Route path="/features" element={<FeaturesPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/ticket/:ticketUuid" element={<DigitalTicket />} />

      {/* Customer Portal */}
      <Route
        path="/customer"
        element={
          <ProtectedRoute allowedRoles={['customer', 'admin']}>
            <DashboardLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/customer/dashboard" replace />} />
        <Route path="dashboard" element={<CustomerDashboard />} />
        <Route path="vehicles" element={<MyVehicles />} />
        <Route path="book" element={<BookValet />} />
        <Route path="ticket/:ticketUuid" element={<DigitalTicket />} />
        <Route path="tracking/:ticketId" element={<LiveTracking />} />
        <Route path="inspection/:ticketId" element={<InspectionReport />} />
        <Route path="history" element={<ParkingHistory />} />
        <Route path="notifications" element={<CustomerNotifications />} />
      </Route>

      {/* Valet Staff Portal */}
      <Route
        path="/staff"
        element={
          <ProtectedRoute allowedRoles={['valet_staff', 'admin']}>
            <DashboardLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/staff/dashboard" replace />} />
        <Route path="dashboard" element={<StaffDashboard />} />
        <Route path="incoming" element={<IncomingVehicles />} />
        <Route path="checkin/:ticketId" element={<CheckInWizard />} />
        <Route path="checkout/:ticketId" element={<CheckOutWizard />} />
        <Route path="parking" element={<ParkingAllocation />} />
        <Route path="retrieval" element={<RetrievalQueue />} />
        <Route path="gps" element={<GPSMonitoring />} />
      </Route>

      {/* Admin Management Portal */}
      <Route
        path="/admin"
        element={
          <ProtectedRoute allowedRoles={['admin']}>
            <DashboardLayout />
          </ProtectedRoute>
        }
      >
        <Route index element={<Navigate to="/admin/dashboard" replace />} />
        <Route path="dashboard" element={<AdminDashboard />} />
        <Route path="analytics" element={<AIAnalytics />} />
        <Route path="alerts" element={<SecurityAlerts />} />
        <Route path="staff" element={<StaffManagement />} />
        <Route path="customers" element={<CustomerManagement />} />
        <Route path="parking" element={<ParkingManagement />} />
        <Route path="reports" element={<Reports />} />
      </Route>

      {/* Fallback */}
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default App;
