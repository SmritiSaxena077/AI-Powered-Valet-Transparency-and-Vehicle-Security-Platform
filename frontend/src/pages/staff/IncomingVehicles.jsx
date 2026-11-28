import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { ticketService } from '../../services/api';
import { ArrowRightLeft, Car, Clock, Sparkles, ArrowRight, CheckCircle2 } from 'lucide-react';

const IncomingVehicles = () => {
  const [tickets, setTickets] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    ticketService.getAll()
      .then((res) => setTickets(res.data))
      .catch((err) => console.error(err))
      .finally(() => setLoading(false));
  }, []);

  const incoming = tickets.filter((t) => t.status === 'requested' || t.status === 'checked_in');

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
          <ArrowRightLeft className="w-6 h-6 text-cyan-400" />
          Vehicle Arrival Portico Queue
        </h1>
        <p className="text-xs text-slate-400">
          Incoming vehicles waiting for multi-angle AI damage assessment and parking slot assignment
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {incoming.length === 0 ? (
          <div className="col-span-full py-16 text-center text-slate-500 text-xs rounded-2xl glass-panel">
            No incoming vehicles currently waiting at portico.
          </div>
        ) : (
          incoming.map((t) => (
            <div key={t.id} className="p-6 rounded-2xl glass-panel border border-slate-800 space-y-4 hover:border-cyan-500/40 transition">
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-bold text-cyan-400 px-2.5 py-1 rounded bg-cyan-500/10 border border-cyan-500/25">
                  {t.ticket_uuid}
                </span>
                <span className={`px-2 py-0.5 rounded text-[10px] font-semibold uppercase ${
                  t.status === 'checked_in' ? 'bg-blue-500/20 text-blue-400' : 'bg-amber-500/20 text-amber-300'
                }`}>
                  {t.status.replace('_', ' ')}
                </span>
              </div>

              <div>
                <h3 className="text-lg font-bold text-white">{t.vehicle?.make} {t.vehicle?.model}</h3>
                <p className="text-xs font-mono text-slate-400">{t.vehicle?.license_plate} &bull; {t.vehicle?.color} ({t.vehicle?.vehicle_type})</p>
                <p className="text-xs text-slate-500 mt-1">Customer: {t.customer?.full_name}</p>
              </div>

              {t.notes && (
                <p className="text-xs text-slate-400 italic bg-slate-900/60 p-2.5 rounded-lg border border-slate-800">
                  "{t.notes}"
                </p>
              )}

              <div className="pt-2 border-t border-slate-800 flex items-center justify-between">
                <span className="text-[11px] font-mono text-slate-500">
                  {new Date(t.created_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                </span>
                <Link
                  to={`/staff/checkin/${t.id}`}
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-xs shadow-md shadow-cyan-500/20 hover:opacity-95 transition flex items-center gap-1.5"
                >
                  {t.status === 'checked_in' ? 'Continue Check-In' : 'Start Check-In Scan'}
                  <ArrowRight className="w-3.5 h-3.5" />
                </Link>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};

export default IncomingVehicles;
