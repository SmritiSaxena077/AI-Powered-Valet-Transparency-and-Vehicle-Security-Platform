import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ticketService, parkingService, retrievalService, securityService } from '../../services/api';
import StatCard from '../../components/StatCard';
import {
  ArrowRightLeft, ParkingSquare, Clock, ShieldAlert,
  ArrowRight, CheckCircle2, Navigation, Eye, User
} from 'lucide-react';

const StaffDashboard = () => {
  const { user } = useAuth();
  const [tickets, setTickets] = useState([]);
  const [retrievalQueue, setRetrievalQueue] = useState([]);
  const [parkingStats, setParkingStats] = useState({});
  const [activeAlerts, setActiveAlerts] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      try {
        const [tRes, rRes, pRes, sRes] = await Promise.all([
          ticketService.getAll(),
          retrievalService.getQueue(),
          parkingService.getStats(),
          securityService.getAlerts('active')
        ]);
        setTickets(tRes.data);
        setRetrievalQueue(rRes.data);
        setParkingStats(pRes.data);
        setActiveAlerts(sRes.data);
      } catch (err) {
        console.error(err);
      } finally {
        setLoading(false);
      }
    };
    fetchData();
  }, []);

  const incomingTickets = tickets.filter((t) => t.status === 'requested');
  const parkedTickets = tickets.filter((t) => t.status === 'parked');

  return (
    <div className="space-y-8">
      {/* Staff Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Valet Attendant Command Terminal
          </h1>
          <p className="text-xs sm:text-sm text-slate-400">
            Logged in as <strong className="text-cyan-400">{user?.full_name}</strong> &bull; Employee Code: VALET-001
          </p>
        </div>

        <div className="flex items-center gap-3">
          <Link
            to="/staff/incoming"
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-xs shadow-lg shadow-cyan-500/20 hover:opacity-95 transition flex items-center gap-1.5"
          >
            <ArrowRightLeft className="w-4 h-4" />
            Check-In Arrival Portico
          </Link>
          <Link
            to="/staff/retrieval"
            className="px-4 py-2.5 rounded-xl bg-purple-500/20 border border-purple-500/30 hover:bg-purple-500/30 text-purple-300 font-bold text-xs transition flex items-center gap-1.5"
          >
            <Clock className="w-4 h-4" />
            Dispatch Queue ({retrievalQueue.length})
          </Link>
        </div>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Incoming Arrivals"
          value={incomingTickets.length}
          subtext="Pending 4-angle condition scan"
          icon={ArrowRightLeft}
          variant="amber"
        />
        <StatCard
          title="Currently Parked"
          value={parkedTickets.length}
          subtext={`Occupancy: ${parkingStats.occupancy_rate_pct || 0}%`}
          icon={ParkingSquare}
          variant="cyan"
        />
        <StatCard
          title="Active Retrievals"
          value={retrievalQueue.length}
          subtext="Ranked by AI priority queue"
          icon={Clock}
          variant="violet"
        />
        <StatCard
          title="Active Geofence Alerts"
          value={activeAlerts.length}
          subtext={activeAlerts.length > 0 ? 'Requires attention' : 'All perimeters nominal'}
          icon={ShieldAlert}
          variant={activeAlerts.length > 0 ? 'rose' : 'emerald'}
        />
      </div>

      {/* Two Columns: Incoming Arrivals vs Retrieval Queue */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Incoming Arrivals to Check-In */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-800 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <ArrowRightLeft className="w-4 h-4 text-cyan-400" />
              Incoming Portico Queue (Pending Check-In)
            </h3>
            <span className="text-xs font-mono text-cyan-400 font-bold">{incomingTickets.length} Vehicles</span>
          </div>

          <div className="space-y-3">
            {incomingTickets.length === 0 ? (
              <div className="py-8 text-center text-slate-500 text-xs">
                No vehicles currently waiting at portico for check-in.
              </div>
            ) : (
              incomingTickets.map((t) => (
                <div key={t.id} className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
                  <div>
                    <span className="font-mono text-xs font-bold text-cyan-400">{t.ticket_uuid}</span>
                    <h4 className="font-bold text-white text-sm">{t.vehicle?.make} {t.vehicle?.model}</h4>
                    <p className="text-xs text-slate-400 font-mono">{t.vehicle?.license_plate} &bull; {t.vehicle?.color}</p>
                  </div>
                  <Link
                    to={`/staff/checkin/${t.id}`}
                    className="px-3.5 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs transition"
                  >
                    Start Check-In Scan &rarr;
                  </Link>
                </div>
              ))
            )}
          </div>
        </div>

        {/* Real-Time Predictive Retrieval Queue */}
        <div className="p-6 rounded-2xl glass-panel border border-slate-800 space-y-4">
          <div className="flex items-center justify-between border-b border-slate-800 pb-3">
            <h3 className="text-base font-bold text-white flex items-center gap-2">
              <Clock className="w-4 h-4 text-purple-400" />
              Active Retrieval Queue (AI Prioritized)
            </h3>
            <Link to="/staff/retrieval" className="text-xs font-semibold text-purple-400 hover:underline">
              View Full Queue &rarr;
            </Link>
          </div>

          <div className="space-y-3">
            {retrievalQueue.length === 0 ? (
              <div className="py-8 text-center text-slate-500 text-xs">
                No vehicle retrievals in queue.
              </div>
            ) : (
              retrievalQueue.map((req) => (
                <div key={req.id} className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                        req.priority_level === 'High' ? 'bg-rose-500/20 text-rose-400 border border-rose-500/30' : 'bg-purple-500/20 text-purple-300'
                      }`}>
                        {req.priority_level} Priority
                      </span>
                      <span className="font-mono text-xs text-slate-400">Est: {req.estimated_retrieval_mins} min</span>
                    </div>
                    <h4 className="font-bold text-white text-sm">{req.ticket?.vehicle?.make} {req.ticket?.vehicle?.model}</h4>
                    <p className="text-xs text-slate-400 font-mono">
                      Slot: {req.ticket?.parking_slot?.slot_number || 'VIP Bay'} &bull; Status: <strong className="text-cyan-400">{req.status}</strong>
                    </p>
                  </div>

                  <Link
                    to="/staff/retrieval"
                    className="px-3.5 py-2 rounded-xl bg-purple-500 hover:bg-purple-400 text-white font-bold text-xs transition"
                  >
                    Manage
                  </Link>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default StaffDashboard;
