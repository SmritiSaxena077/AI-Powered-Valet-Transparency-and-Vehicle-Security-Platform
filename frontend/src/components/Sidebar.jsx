import React from 'react';
import { NavLink } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  LayoutDashboard, Car, Ticket, Navigation, Eye, Bell, Clock,
  CheckCircle2, AlertTriangle, BarChart3, Users, ParkingSquare,
  ShieldAlert, FileText, ArrowRightLeft, Sparkles
} from 'lucide-react';

const Sidebar = () => {
  const { user } = useAuth();
  const role = user?.role || 'customer';

  const customerLinks = [
    { name: 'Dashboard', to: '/customer/dashboard', icon: LayoutDashboard },
    { name: 'My Vehicles', to: '/customer/vehicles', icon: Car },
    { name: 'Book Valet', to: '/customer/book', icon: Sparkles },
    { name: 'Parking History', to: '/customer/history', icon: Clock },
    { name: 'Notifications', to: '/customer/notifications', icon: Bell },
  ];

  const staffLinks = [
    { name: 'Staff Command', to: '/staff/dashboard', icon: LayoutDashboard },
    { name: 'Vehicle Check-In', to: '/staff/incoming', icon: ArrowRightLeft },
    { name: 'Parking Grid', to: '/staff/parking', icon: ParkingSquare },
    { name: 'Retrieval Queue', to: '/staff/retrieval', icon: CheckCircle2 },
    { name: 'GPS & Joyride Radar', to: '/staff/gps', icon: Navigation },
  ];

  const adminLinks = [
    { name: 'Executive Overview', to: '/admin/dashboard', icon: LayoutDashboard },
    { name: 'AI & ML Analytics', to: '/admin/analytics', icon: BarChart3 },
    { name: 'Security Alerts', to: '/admin/alerts', icon: ShieldAlert },
    { name: 'Parking Inventory', to: '/admin/parking', icon: ParkingSquare },
    { name: 'Valet Staff', to: '/admin/staff', icon: Users },
    { name: 'Customers', to: '/admin/customers', icon: Users },
    { name: 'Audit Reports', to: '/admin/reports', icon: FileText },
  ];

  const links = role === 'admin' ? adminLinks : (role === 'valet_staff' ? staffLinks : customerLinks);

  return (
    <aside className="w-64 border-r border-slate-200/90 bg-white/95 flex flex-col justify-between py-6 px-4 shadow-sm sticky top-16 h-[calc(100vh-4rem)] shrink-0">
      <div>
        <div className="px-3 mb-6">
          <p className="text-[11px] font-mono uppercase tracking-wider text-slate-400 font-semibold">
            {role.replace('_', ' ')} Navigation
          </p>
        </div>

        <nav className="space-y-1.5">
          {links.map((link) => {
            const Icon = link.icon;
            return (
              <NavLink
                key={link.to}
                to={link.to}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-3.5 py-2.5 rounded-xl text-sm font-medium transition ${
                    isActive
                      ? 'bg-gradient-to-r from-sky-50 to-blue-50 text-sky-700 border border-sky-200 shadow-sm'
                      : 'text-slate-600 hover:text-slate-900 hover:bg-slate-100/80'
                  }`
                }
              >
                <Icon className="w-4 h-4 flex-shrink-0" />
                <span>{link.name}</span>
              </NavLink>
            );
          })}
        </nav>
      </div>

      {/* Quick Status Footer */}
      <div className="px-3 pt-4 border-t border-slate-200">
        <div className="p-3 rounded-xl bg-slate-50 border border-slate-200 text-xs">
          <div className="flex items-center justify-between text-slate-600 mb-1">
            <span>Valet Node</span>
            <span className="text-emerald-600 font-mono font-semibold">NODE-SF-01</span>
          </div>
          <div className="flex items-center justify-between text-slate-600">
            <span>AI Geofence</span>
            <span className="text-sky-600 font-mono font-semibold">400m Active</span>
          </div>
        </div>
      </div>
    </aside>
  );
};

export default Sidebar;
