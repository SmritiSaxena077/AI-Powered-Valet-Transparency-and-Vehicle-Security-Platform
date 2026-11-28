import React, { useState, useEffect } from 'react';
import { securityService } from '../../services/api';
import { ShieldAlert, AlertTriangle, CheckCircle2, ShieldCheck, Filter } from 'lucide-react';

const SecurityAlerts = () => {
  const [alerts, setAlerts] = useState([]);
  const [filter, setFilter] = useState('ALL');
  const [resolvingId, setResolvingId] = useState(null);
  const [loading, setLoading] = useState(true);

  const fetchAlerts = async () => {
    try {
      const res = await securityService.getAlerts();
      setAlerts(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchAlerts();
  }, []);

  const handleResolve = async (alertId) => {
    const notes = prompt('Enter resolution notes for the compliance audit log:', 'Verified by security desk. Authorized vehicle movement.');
    if (notes === null) return;
    setResolvingId(alertId);
    try {
      await securityService.resolveAlert(alertId, notes);
      fetchAlerts();
    } catch (err) {
      alert('Failed to resolve alert.');
    } finally {
      setResolvingId(null);
    }
  };

  const filtered = filter === 'ALL'
    ? alerts
    : alerts.filter((a) => a.status.toUpperCase() === filter);

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
            <ShieldAlert className="w-6 h-6 text-rose-400" />
            Security Incident Sentry & Alert Log
          </h1>
          <p className="text-xs text-slate-400">
            Automated alerts triggered by geofence breaches, speeding in bays, aggressive driving, or checkout damages
          </p>
        </div>

        <div className="flex items-center gap-2">
          {['ALL', 'ACTIVE', 'RESOLVED'].map((f) => (
            <button
              key={f}
              onClick={() => setFilter(f)}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold font-mono transition ${
                filter === f
                  ? 'bg-rose-500 text-white shadow-md shadow-rose-500/20'
                  : 'bg-slate-900 border border-slate-800 text-slate-400 hover:text-white'
              }`}
            >
              {f} ({f === 'ALL' ? alerts.length : alerts.filter(a => a.status.toUpperCase() === f).length})
            </button>
          ))}
        </div>
      </div>

      {/* Incident List */}
      <div className="space-y-4">
        {filtered.length === 0 ? (
          <div className="p-12 text-center text-slate-500 text-xs rounded-2xl glass-panel">
            No incident alerts found for the selected filter.
          </div>
        ) : (
          filtered.map((al) => {
            const isActive = al.status === 'active';
            const isCritical = al.severity === 'critical';

            return (
              <div
                key={al.id}
                className={`p-6 rounded-2xl glass-panel border transition flex flex-col md:flex-row md:items-center justify-between gap-4 ${
                  isActive
                    ? (isCritical ? 'border-rose-500/50 bg-rose-500/10' : 'border-amber-500/40 bg-amber-500/5')
                    : 'border-slate-800'
                }`}
              >
                <div className="flex items-start gap-3.5">
                  <div className={`p-2.5 rounded-xl flex-shrink-0 ${
                    isActive ? (isCritical ? 'bg-rose-500/20 text-rose-400 animate-pulse' : 'bg-amber-500/20 text-amber-400') : 'bg-slate-800 text-slate-400'
                  }`}>
                    {isActive ? <AlertTriangle className="w-5 h-5" /> : <CheckCircle2 className="w-5 h-5 text-emerald-400" />}
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center gap-2">
                      <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase font-mono ${
                        isCritical ? 'bg-rose-500 text-white' : 'bg-slate-800 text-slate-300'
                      }`}>
                        {al.severity} Severity
                      </span>
                      <span className="font-mono text-xs text-slate-400">
                        Type: {al.alert_type.replace('_', ' ').toUpperCase()}
                      </span>
                      <span className="text-slate-500 text-xs">&bull; {new Date(al.created_at).toLocaleString()}</span>
                    </div>

                    <h3 className="text-base font-bold text-white">{al.title}</h3>
                    <p className="text-xs text-slate-400 max-w-2xl leading-relaxed">{al.description}</p>

                    {al.resolved_by && (
                      <p className="text-[11px] font-mono text-emerald-400 pt-1">
                        Resolved by: {al.resolved_by} ({new Date(al.resolved_at).toLocaleString()})
                      </p>
                    )}
                  </div>
                </div>

                {isActive && (
                  <button
                    onClick={() => handleResolve(al.id)}
                    disabled={resolvingId === al.id}
                    className="px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:border-emerald-400 hover:bg-emerald-500/10 text-emerald-400 text-xs font-bold transition flex items-center gap-1.5 flex-shrink-0"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    {resolvingId === al.id ? 'Resolving...' : 'Mark Incident Resolved'}
                  </button>
                )}
              </div>
            );
          })
        )}
      </div>
    </div>
  );
};

export default SecurityAlerts;
