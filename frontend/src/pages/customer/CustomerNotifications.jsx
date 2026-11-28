import React, { useState, useEffect } from 'react';
import { notificationService } from '../../services/api';
import { Bell, AlertTriangle, CheckCircle, Info, ShieldAlert } from 'lucide-react';

const CustomerNotifications = () => {
  const [notifications, setNotifications] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    notificationService.getAll()
      .then((res) => setNotifications(res.data.notifications || []))
      .catch((err) => console.error(err))
      .finally(() => setLoading(false));
  }, []);

  const getIcon = (type) => {
    switch (type) {
      case 'danger':
        return <ShieldAlert className="w-5 h-5 text-rose-400" />;
      case 'warning':
        return <AlertTriangle className="w-5 h-5 text-amber-400" />;
      case 'success':
        return <CheckCircle className="w-5 h-5 text-emerald-400" />;
      default:
        return <Info className="w-5 h-5 text-cyan-400" />;
    }
  };

  return (
    <div className="max-w-3xl mx-auto space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
          <Bell className="w-6 h-6 text-cyan-400" />
          Security Alerts & System Notifications
        </h1>
        <p className="text-xs text-slate-400">Chronological feed of handovers, parking milestones, and geofence radars</p>
      </div>

      <div className="space-y-3">
        {notifications.length === 0 ? (
          <div className="p-8 rounded-2xl glass-panel text-center text-slate-500 text-xs">
            No active alerts or notifications at this time.
          </div>
        ) : (
          notifications.map((n) => (
            <div
              key={n.id}
              className={`p-4 rounded-2xl glass-panel border flex items-start gap-3.5 transition ${
                n.type === 'danger'
                  ? 'border-rose-500/40 bg-rose-500/5'
                  : (n.type === 'warning' ? 'border-amber-500/40 bg-amber-500/5' : 'border-slate-800')
              }`}
            >
              <div className="p-2 rounded-xl bg-slate-900 border border-slate-800 flex-shrink-0">
                {getIcon(n.type)}
              </div>
              <div className="flex-1 space-y-1">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-white">{n.title}</h3>
                  <span className="text-[11px] font-mono text-slate-500">
                    {new Date(n.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                  </span>
                </div>
                <p className="text-xs text-slate-400 leading-relaxed">{n.message}</p>
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
};

export default CustomerNotifications;
