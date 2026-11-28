import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { retrievalService } from '../../services/api';
import { Clock, Car, Sparkles, CheckCircle2, User, ArrowRight, ArrowLeft } from 'lucide-react';

const RetrievalQueue = () => {
  const [queue, setQueue] = useState([]);
  const [loading, setLoading] = useState(true);

  const fetchQueue = async () => {
    try {
      const res = await retrievalService.getQueue();
      setQueue(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchQueue();
    const interval = setInterval(fetchQueue, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleUpdateStatus = async (requestId, nextStatus) => {
    try {
      await retrievalService.updateStatus(requestId, nextStatus);
      fetchQueue();
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to update retrieval status.');
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
            <Clock className="w-6 h-6 text-purple-400" />
            AI Predictive Vehicle Retrieval Queue
          </h1>
          <p className="text-xs text-slate-400">
            Dispatch queue intelligently prioritized by Random Forest regression arrival predictions
          </p>
        </div>

        <span className="text-xs font-mono px-3 py-1.5 rounded-xl bg-purple-500/10 border border-purple-500/30 text-purple-300 font-bold">
          {queue.length} Active Requests
        </span>
      </div>

      {/* Queue Cards */}
      <div className="space-y-4">
        {queue.length === 0 ? (
          <div className="p-12 text-center text-slate-500 text-xs rounded-2xl glass-panel">
            Retrieval queue is currently clear. No pending requests.
          </div>
        ) : (
          queue.map((req, idx) => {
            const isHigh = req.priority_level === 'High';
            return (
              <div
                key={req.id}
                className={`p-6 rounded-2xl glass-panel border transition flex flex-col md:flex-row md:items-center justify-between gap-6 ${
                  isHigh ? 'border-rose-500/40 bg-rose-500/5' : 'border-slate-800'
                }`}
              >
                {/* Left: Priority Badge & Vehicle info */}
                <div className="flex items-start gap-4">
                  <div className="w-12 h-12 rounded-xl bg-purple-500/20 text-purple-400 font-mono font-bold text-lg flex items-center justify-center flex-shrink-0">
                    #{idx + 1}
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase font-mono ${
                        isHigh ? 'bg-rose-500/20 text-rose-400 border border-rose-500/30' : 'bg-purple-500/20 text-purple-300'
                      }`}>
                        {req.priority_level} Priority
                      </span>
                      <span className="text-xs font-mono text-cyan-400 font-bold">
                        Slot {req.ticket?.parking_slot?.slot_number || 'VIP Bay 01'}
                      </span>
                      <span className="text-slate-500 text-xs">&bull; {req.ticket?.parking_slot?.floor_level || 'Ground'}</span>
                    </div>

                    <h3 className="text-lg font-bold text-white">
                      {req.ticket?.vehicle?.make} {req.ticket?.vehicle?.model}
                    </h3>
                    <p className="text-xs text-slate-400 font-mono">
                      Plate: {req.ticket?.vehicle?.license_plate} &bull; Color: {req.ticket?.vehicle?.color}
                    </p>
                    {req.customer_notes && (
                      <p className="text-xs text-slate-400 italic">"{req.customer_notes}"</p>
                    )}
                  </div>
                </div>

                {/* Center: AI Predicted Wait Time */}
                <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800 text-center min-w-[160px]">
                  <span className="text-[10px] font-mono uppercase text-slate-500 block">AI Estimated Arrival</span>
                  <span className="text-2xl font-extrabold font-mono text-purple-400">
                    {req.estimated_retrieval_mins} min
                  </span>
                  <span className="text-[10px] text-slate-400 block">Random Forest Model</span>
                </div>

                {/* Right: Stage Actions */}
                <div className="flex items-center gap-2">
                  {req.status === 'queued' && (
                    <button
                      onClick={() => handleUpdateStatus(req.id, 'fetching')}
                      className="px-4 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold text-xs shadow-md shadow-cyan-500/20 transition flex items-center gap-1.5"
                    >
                      <Car className="w-3.5 h-3.5" /> Start Fetching Car
                    </button>
                  )}

                  {req.status === 'fetching' && (
                    <button
                      onClick={() => handleUpdateStatus(req.id, 'ready')}
                      className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-emerald-400 to-teal-500 text-slate-950 font-bold text-xs shadow-md shadow-emerald-500/20 transition flex items-center gap-1.5 animate-pulse"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" /> Mark Ready at Portico
                    </button>
                  )}

                  {req.status === 'ready' && (
                    <Link
                      to={`/staff/checkout/${req.ticket_id}`}
                      className="px-4 py-2.5 rounded-xl bg-emerald-500 hover:bg-emerald-400 text-slate-950 font-bold text-xs shadow-md shadow-emerald-500/20 transition flex items-center gap-1.5"
                    >
                      Verify Return & Checkout &rarr;
                    </Link>
                  )}
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};

export default RetrievalQueue;
