import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { adminService } from '../../services/api';
import StatCard from '../../components/StatCard';
import {
  Users, Car, ParkingSquare, ShieldAlert, Clock,
  Eye, BarChart3, TrendingUp, AlertTriangle, ArrowRight
} from 'lucide-react';
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer,
  BarChart, Bar, CartesianGrid
} from 'recharts';

const AdminDashboard = () => {
  const [kpis, setKpis] = useState(null);
  const [charts, setCharts] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [kRes, cRes] = await Promise.all([
          adminService.getKPIs(),
          adminService.getCharts(),
        ]);
        setKpis(kRes.data);
        setCharts(cRes.data);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  return (
    <div className="space-y-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Executive Command & Intelligence Dashboard
          </h1>
          <p className="text-xs sm:text-sm text-slate-400">
            Real-time telemetry, database metrics, security sentry, and machine learning performance
          </p>
        </div>

        <div className="flex items-center gap-3">
          <Link
            to="/admin/analytics"
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-xs shadow-lg shadow-cyan-500/20 hover:opacity-95 transition flex items-center gap-1.5"
          >
            <BarChart3 className="w-4 h-4" />
            AI & ML Analytics
          </Link>
          <Link
            to="/admin/alerts"
            className="px-4 py-2.5 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-300 font-bold text-xs transition flex items-center gap-1.5"
          >
            <ShieldAlert className="w-4 h-4" />
            Incidents ({kpis?.active_alerts || 0})
          </Link>
        </div>
      </div>

      {/* KPI Cards Row 1 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Total Customers"
          value={kpis?.total_customers || 0}
          subtext={`${kpis?.total_vehicles || 0} Registered Vehicles`}
          icon={Users}
          variant="cyan"
        />
        <StatCard
          title="Currently Parked"
          value={kpis?.currently_parked || 0}
          subtext={`Available Bays: ${kpis?.available_slots || 0}`}
          icon={Car}
          variant="emerald"
        />
        <StatCard
          title="Parking Occupancy"
          value={`${kpis?.occupancy_rate || 0}%`}
          subtext={`${kpis?.total_slots || 0} Total Capacity`}
          icon={ParkingSquare}
          variant="cyan"
        />
        <StatCard
          title="Average Retrieval"
          value={`${kpis?.avg_retrieval_time_mins || 6.2} min`}
          subtext="AI Scheduled & Dispatched"
          icon={Clock}
          variant="violet"
        />
      </div>

      {/* KPI Cards Row 2: AI & Security */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <StatCard
          title="Active Security Incidents"
          value={kpis?.active_alerts || 0}
          subtext={kpis?.active_alerts > 0 ? "Immediate attention required" : "Perimeter clear"}
          icon={ShieldAlert}
          variant={kpis?.active_alerts > 0 ? "rose" : "emerald"}
        />
        <StatCard
          title="Checkout Damages Flagged"
          value={kpis?.new_damages_count || 0}
          subtext="SSIM Differential Verified"
          icon={Eye}
          variant={kpis?.new_damages_count > 0 ? "amber" : "emerald"}
        />
        <StatCard
          title="Valet Staff Attendants"
          value={kpis?.total_staff || 0}
          subtext="Active on shift"
          icon={Users}
          variant="cyan"
        />
      </div>

      {/* Interactive Recharts Analytics Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Chart 1: Weekly Activity */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-800 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <div>
              <h3 className="text-base font-bold text-white">Daily Vehicle Traffic & Arrivals</h3>
              <p className="text-xs text-slate-400">Incoming check-ins vs completed retrievals</p>
            </div>
            <span className="text-xs font-mono text-cyan-400 font-bold">Past 7 Days</span>
          </div>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={charts?.weekly_activity || []}>
                <defs>
                  <linearGradient id="checkinGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#00F2FE" stopOpacity={0.4}/>
                    <stop offset="95%" stopColor="#00F2FE" stopOpacity={0}/>
                  </linearGradient>
                  <linearGradient id="retrievalGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#7F56D9" stopOpacity={0.4}/>
                    <stop offset="95%" stopColor="#7F56D9" stopOpacity={0}/>
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="day" stroke="#64748B" fontSize={11} />
                <YAxis stroke="#64748B" fontSize={11} />
                <Tooltip contentStyle={{ backgroundColor: '#0D1424', borderColor: '#334155', borderRadius: '12px' }} />
                <Area type="monotone" dataKey="checkins" stroke="#00F2FE" strokeWidth={2} fillOpacity={1} fill="url(#checkinGrad)" name="Check-Ins" />
                <Area type="monotone" dataKey="retrievals" stroke="#7F56D9" strokeWidth={2} fillOpacity={1} fill="url(#retrievalGrad)" name="Retrievals" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Chart 2: Predicted vs Actual Retrieval Times */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-800 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <div>
              <h3 className="text-base font-bold text-white">AI Predicted vs Actual Retrieval Time</h3>
              <p className="text-xs text-slate-400">Random Forest Regressor vs Baseline Linear Model</p>
            </div>
            <Link to="/admin/analytics" className="text-xs font-semibold text-cyan-400 hover:underline">
              Full Model Benchmarks &rarr;
            </Link>
          </div>

          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts?.retrieval_comparison || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1E293B" />
                <XAxis dataKey="vehicle" stroke="#64748B" fontSize={10} />
                <YAxis stroke="#64748B" fontSize={11} unit="m" />
                <Tooltip contentStyle={{ backgroundColor: '#0D1424', borderColor: '#334155', borderRadius: '12px' }} />
                <Bar dataKey="predicted" fill="#00F2FE" name="AI Predicted" radius={[4, 4, 0, 0]} />
                <Bar dataKey="actual" fill="#10B981" name="Actual Wait" radius={[4, 4, 0, 0]} />
                <Bar dataKey="baseline" fill="#64748B" name="Legacy Baseline" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AdminDashboard;
