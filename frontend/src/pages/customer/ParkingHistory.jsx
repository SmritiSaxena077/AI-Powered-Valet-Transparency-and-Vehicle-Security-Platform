import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { ticketService } from '../../services/api';
import { Clock, Ticket, Car, QrCode, ArrowRight, Eye, Navigation } from 'lucide-react';

const ParkingHistory = () => {
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    ticketService.getAll()
      .then((res) => setTickets(res.data))
      .catch((err) => console.error(err))
      .finally(() => setLoading(false));
  }, []);

  const getStatusBadge = (status) => {
    switch (status) {
      case 'completed':
        return <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-500/20 text-emerald-400">Completed</span>;
      case 'parked':
        return <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-blue-500/20 text-blue-400">Currently Parked</span>;
      case 'retrieval_requested':
        return <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-purple-500/20 text-purple-400">Retrieval Queued</span>;
      default:
        return <span className="px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-slate-800 text-slate-400">{status}</span>;
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white">Parking History & Sessions</h1>
        <p className="text-xs text-slate-400">Complete audit trail of all previous and active valet parking passes</p>
      </div>

      <div className="rounded-2xl glass-panel border border-slate-800 overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/80 border-b border-slate-800 text-slate-400 font-mono uppercase">
              <tr>
                <th className="py-3.5 px-4">Ticket Token</th>
                <th className="py-3.5 px-4">Vehicle</th>
                <th className="py-3.5 px-4">Check-In</th>
                <th className="py-3.5 px-4">Check-Out</th>
                <th className="py-3.5 px-4">Slot</th>
                <th className="py-3.5 px-4">Status</th>
                <th className="py-3.5 px-4">Fee</th>
                <th className="py-3.5 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {tickets.length === 0 ? (
                <tr>
                  <td colSpan="8" className="py-8 text-center text-slate-500">
                    No valet parking sessions recorded yet.
                  </td>
                </tr>
              ) : (
                tickets.map((t) => (
                  <tr key={t.id} className="hover:bg-slate-850/50 transition">
                    <td className="py-3.5 px-4 font-mono font-bold text-cyan-400">
                      {t.ticket_uuid}
                    </td>
                    <td className="py-3.5 px-4 font-semibold text-white">
                      {t.vehicle?.make} {t.vehicle?.model}
                      <span className="block text-[10px] font-mono text-slate-400">{t.vehicle?.license_plate}</span>
                    </td>
                    <td className="py-3.5 px-4 text-slate-400">
                      {t.check_in_time ? new Date(t.check_in_time).toLocaleString() : 'Pending'}
                    </td>
                    <td className="py-3.5 px-4 text-slate-400">
                      {t.check_out_time ? new Date(t.check_out_time).toLocaleString() : 'Active'}
                    </td>
                    <td className="py-3.5 px-4 font-mono text-emerald-400">
                      {t.parking_slot?.slot_number || 'VIP Bay'}
                    </td>
                    <td className="py-3.5 px-4">
                      {getStatusBadge(t.status)}
                    </td>
                    <td className="py-3.5 px-4 font-mono font-semibold">
                      ${t.fee.toFixed(2)}
                    </td>
                    <td className="py-3.5 px-4 text-right space-x-2">
                      <Link
                        to={`/customer/ticket/${t.ticket_uuid}`}
                        className="p-1.5 rounded-lg bg-slate-900 border border-slate-700 hover:border-cyan-400 text-cyan-400 inline-block"
                        title="View Pass"
                      >
                        <QrCode className="w-3.5 h-3.5" />
                      </Link>
                      <Link
                        to={`/customer/inspection/${t.id}`}
                        className="p-1.5 rounded-lg bg-slate-900 border border-slate-700 hover:border-cyan-400 text-slate-300 hover:text-white inline-block"
                        title="Inspection"
                      >
                        <Eye className="w-3.5 h-3.5" />
                      </Link>
                      <Link
                        to={`/customer/tracking/${t.id}`}
                        className="p-1.5 rounded-lg bg-slate-900 border border-slate-700 hover:border-blue-400 text-blue-400 inline-block"
                        title="GPS"
                      >
                        <Navigation className="w-3.5 h-3.5" />
                      </Link>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default ParkingHistory;
