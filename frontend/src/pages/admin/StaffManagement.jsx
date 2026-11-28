import React, { useState, useEffect } from 'react';
import { adminService } from '../../services/api';
import { Users, Star, CheckCircle, Clock } from 'lucide-react';

const StaffManagement = () => {
  const [staff, setStaff] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminService.getStaff()
      .then((res) => setStaff(res.data))
      .catch((err) => console.error(err))
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
          <Users className="w-6 h-6 text-cyan-400" />
          Valet Staff Attendant Directory & Performance
        </h1>
        <p className="text-xs text-slate-400">
          Monitor staff shift statuses, ratings, and cumulative vehicle retrievals
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
        {staff.map((s) => (
          <div key={s.id} className="p-6 rounded-2xl glass-panel border border-slate-800 space-y-4">
            <div className="flex items-center justify-between">
              <span className="font-mono text-xs font-bold text-cyan-400 px-2.5 py-1 rounded bg-cyan-500/10 border border-cyan-500/25">
                {s.employee_code}
              </span>
              <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                s.shift_status === 'active' ? 'bg-emerald-500/20 text-emerald-400' : 'bg-slate-800 text-slate-400'
              }`}>
                {s.shift_status}
              </span>
            </div>

            <div>
              <h3 className="text-lg font-bold text-white">{s.user?.full_name || 'Attendant'}</h3>
              <p className="text-xs text-slate-400">{s.user?.email}</p>
              <p className="text-xs font-mono text-slate-500 mt-1">{s.phone_number}</p>
            </div>

            <div className="grid grid-cols-2 gap-3 pt-3 border-t border-slate-800 text-xs font-mono">
              <div className="p-2.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-500 block text-[10px] uppercase">Retrievals</span>
                <span className="text-base font-bold text-white">{s.total_retrievals}</span>
              </div>
              <div className="p-2.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-500 block text-[10px] uppercase">Attendant Rating</span>
                <span className="text-base font-bold text-amber-400 flex items-center gap-1">
                  <Star className="w-3.5 h-3.5 fill-amber-400" /> {s.rating.toFixed(2)}
                </span>
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
};

export default StaffManagement;
