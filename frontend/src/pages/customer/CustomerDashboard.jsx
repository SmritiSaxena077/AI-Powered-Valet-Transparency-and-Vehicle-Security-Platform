import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../../context/AuthContext';
import { ticketService, vehicleService, retrievalService } from '../../services/api';
import StatCard from '../../components/StatCard';
import { Car, Ticket, ShieldCheck, Clock, Navigation, QrCode, ArrowRight, AlertTriangle, Sparkles } from 'lucide-react';

const CustomerDashboard = () => {
  const { user } = useAuth();
  const [vehicles, setVehicles] = useState([]);
  const [activeTicket, setActiveTicket] = useState(null);
  const [loading, setLoading] = useState(true);
  const [retrievalLoading, setRetrievalLoading] = useState(false);
  const [retrievalSuccess, setRetrievalSuccess] = useState('');

  const loadData = async () => {
    try {
      const [vRes, tRes] = await Promise.all([
        vehicleService.getAll(),
        ticketService.getAll(),
      ]);
      setVehicles(vRes.data);

      // Find currently active ticket (not completed or cancelled)
      const active = tRes.data.find((t) => !['completed', 'cancelled'].includes(t.status));
      setActiveTicket(active || null);
    } catch (err) {
      console.error('Failed to load customer dashboard data', err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleRequestRetrieval = async () => {
    if (!activeTicket) return;
    setRetrievalLoading(true);
    try {
      const res = await retrievalService.request({
        ticket_id: activeTicket.id,
        customer_notes: 'Retrieval requested from customer dashboard'
      });
      setRetrievalSuccess(`Retrieval queued! Estimated arrival: ${res.data.estimated_retrieval_mins} minutes (${res.data.priority_level} Priority).`);
      loadData();
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to request retrieval');
    } finally {
      setRetrievalLoading(false);
    }
  };

  const getStatusBadge = (status) => {
    switch (status) {
      case 'requested':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-amber-500/20 text-amber-300 border border-amber-500/30">Valet Requested</span>;
      case 'checked_in':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-blue-500/20 text-blue-300 border border-blue-500/30">Inspected & Checked In</span>;
      case 'parked':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/30">Parked & Guarded</span>;
      case 'retrieval_requested':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-purple-500/20 text-purple-300 border border-purple-500/30">Retrieval In Queue</span>;
      case 'in_retrieval':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 animate-pulse">Attendant Fetching Car</span>;
      case 'ready_for_pickup':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-500 text-slate-950 font-bold animate-bounce">Ready at Portico!</span>;
      default:
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-slate-800 text-slate-400">{status}</span>;
    }
  };

  return (
    <div className="space-y-8">
      {/* Welcome Bar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-white tracking-tight">
            Welcome back, <span className="text-cyan-400">{user?.full_name?.split(' ')[0]}</span>
          </h1>
          <p className="text-xs sm:text-sm text-slate-400">
            Real-time security sentry, digital valet tickets, and condition reports
          </p>
        </div>

        <Link
          to="/customer/book"
          className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 text-white font-bold text-sm shadow-md shadow-sky-500/20 hover:opacity-95 transition"
        >
          <Sparkles className="w-4 h-4" />
          Book Valet & Pay at Entry (₹30/hr)
        </Link>
      </div>

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          title="Registered Vehicles"
          value={vehicles.length}
          subtext="Linked to your digital profile"
          icon={Car}
          variant="cyan"
        />
        <StatCard
          title="Active Session"
          value={activeTicket ? '1 Active' : 'None'}
          subtext={activeTicket ? `Slot: ${activeTicket.parking_slot?.slot_number || 'VIP-01'}` : 'Ready for booking'}
          icon={Ticket}
          variant={activeTicket ? 'emerald' : 'cyan'}
        />
        <StatCard
          title="Security Sentry"
          value="400m Geofence"
          subtext="Continuous radar active"
          icon={ShieldCheck}
          variant="emerald"
        />
        <StatCard
          title="Predicted Wait"
          value={activeTicket ? `${activeTicket.estimated_wait_time_mins || 6.0} min` : '~5.0 min'}
          subtext="AI Random Forest Regression"
          icon={Clock}
          variant="violet"
        />
      </div>

      {/* Active Valet Ticket Card */}
      {activeTicket ? (
        <div className="p-6 sm:p-8 rounded-2xl glass-panel-glow border border-cyan-500/30 space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 border-b border-slate-800/80 pb-4">
            <div className="flex items-center gap-3">
              <div className="w-12 h-12 rounded-xl bg-cyan-500/20 text-cyan-400 flex items-center justify-center font-mono font-bold">
                <QrCode className="w-6 h-6" />
              </div>
              <div>
                <span className="text-[11px] font-mono text-cyan-400 uppercase font-semibold">Active Digital Valet Ticket</span>
                <h2 className="text-xl font-bold text-white flex items-center gap-3">
                  {activeTicket.ticket_uuid}
                  {getStatusBadge(activeTicket.status)}
                </h2>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <Link
                to={`/customer/ticket/${activeTicket.ticket_uuid}`}
                className="px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:border-cyan-400 text-xs font-semibold text-slate-200 transition"
              >
                View Full Ticket
              </Link>
              <Link
                to={`/customer/tracking/${activeTicket.id}`}
                className="px-4 py-2 rounded-xl bg-cyan-500/10 border border-cyan-500/30 hover:bg-cyan-500/20 text-xs font-semibold text-cyan-300 transition flex items-center gap-1.5"
              >
                <Navigation className="w-3.5 h-3.5" />
                Live GPS Radar
              </Link>
            </div>
          </div>

          {retrievalSuccess && (
            <div className="p-4 rounded-xl bg-purple-500/10 border border-purple-500/30 text-purple-300 text-xs flex items-center gap-2">
              <Sparkles className="w-4 h-4 flex-shrink-0" />
              <span>{retrievalSuccess}</span>
            </div>
          )}

          {/* Ticket Information Grid */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-xs">
            <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
              <span className="text-slate-500 block uppercase font-mono">Vehicle</span>
              <span className="font-bold text-white text-sm">{activeTicket.vehicle?.make} {activeTicket.vehicle?.model}</span>
              <span className="text-slate-400 font-mono block">{activeTicket.vehicle?.license_plate}</span>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
              <span className="text-slate-500 block uppercase font-mono">Parking Slot</span>
              <span className="font-bold text-cyan-400 text-sm">{activeTicket.parking_slot?.slot_number || 'VIP Bay 01'}</span>
              <span className="text-slate-400 block">{activeTicket.parking_slot?.floor_level || 'Ground Level'}</span>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
              <span className="text-slate-500 block uppercase font-mono">PIN Verification</span>
              <span className="font-bold text-emerald-400 font-mono text-base">{activeTicket.pin_code || '8492'}</span>
              <span className="text-slate-400 block">Show at checkout</span>
            </div>
            <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
              <span className="text-slate-500 block uppercase font-mono">Inspection Status</span>
              <Link to={`/customer/inspection/${activeTicket.id}`} className="font-semibold text-cyan-400 hover:underline block text-sm">
                4-Point Scan Done &rarr;
              </Link>
              <span className="text-slate-400 block">View Damage Report</span>
            </div>
          </div>

          {/* Action Row */}
          <div className="flex flex-col sm:flex-row items-center justify-between gap-4 pt-2">
            <p className="text-xs text-slate-400">
              Need your car? Request retrieval anytime — the AI will estimate arrival and dispatch the nearest valet.
            </p>

            {['parked', 'checked_in'].includes(activeTicket.status) && (
              <button
                onClick={handleRequestRetrieval}
                disabled={retrievalLoading}
                className="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-gradient-to-r from-purple-500 to-indigo-600 text-white font-bold text-xs shadow-lg shadow-purple-500/20 hover:opacity-95 transition disabled:opacity-50 flex items-center justify-center gap-2"
              >
                <Clock className="w-4 h-4" />
                {retrievalLoading ? 'Queuing Retrieval...' : 'Request Vehicle Retrieval Now'}
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className="p-8 rounded-2xl glass-panel border border-slate-800 text-center space-y-4">
          <div className="w-12 h-12 rounded-xl bg-slate-900 text-cyan-400 flex items-center justify-center mx-auto border border-slate-800">
            <Car className="w-6 h-6" />
          </div>
          <h3 className="text-lg font-bold text-white">No Active Valet Session</h3>
          <p className="text-xs text-slate-400 max-w-md mx-auto">
            Ready to park? Request a valet ticket in seconds. Your vehicle will be guarded by 4-angle computer vision inspection and GPS geofence radar.
          </p>
          <Link
            to="/customer/book"
            className="inline-flex items-center gap-2 px-6 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-xs shadow-lg shadow-cyan-500/20"
          >
            <Sparkles className="w-4 h-4" />
            Book Valet Parking Now
          </Link>
        </div>
      )}

      {/* Registered Vehicles Summary */}
      <div className="p-6 rounded-2xl glass-panel border border-slate-800 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="text-lg font-bold text-white flex items-center gap-2">
            <Car className="w-5 h-5 text-cyan-400" />
            My Registered Vehicles
          </h3>
          <Link to="/customer/vehicles" className="text-xs font-semibold text-cyan-400 hover:underline">
            Manage Vehicles &rarr;
          </Link>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {vehicles.map((v) => (
            <div key={v.id} className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 space-y-2">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-bold text-cyan-400 px-2 py-0.5 rounded bg-cyan-500/10 border border-cyan-500/20">
                  {v.license_plate}
                </span>
                <span className="text-[11px] text-slate-500 uppercase">{v.vehicle_type}</span>
              </div>
              <p className="font-bold text-white text-sm">{v.make} {v.model}</p>
              <div className="flex items-center justify-between text-xs text-slate-400 pt-1 border-t border-slate-800/60">
                <span>Color: {v.color}</span>
                <span>Year: {v.year}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};

export default CustomerDashboard;
