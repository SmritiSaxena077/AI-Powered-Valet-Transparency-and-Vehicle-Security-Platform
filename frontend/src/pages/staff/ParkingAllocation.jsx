import React, { useState, useEffect } from 'react';
import { parkingService } from '../../services/api';
import { ParkingSquare, CheckCircle2, AlertTriangle, ShieldCheck, Zap, Crown } from 'lucide-react';

const ParkingAllocation = () => {
  const [slots, setSlots] = useState([]);
  const [selectedSection, setSelectedSection] = useState('ALL');
  const [loading, setLoading] = useState(true);

  const fetchSlots = async () => {
    try {
      const res = await parkingService.getSlots();
      setSlots(res.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchSlots();
  }, []);

  const handleToggleMaintenance = async (slotId) => {
    try {
      await parkingService.toggleStatus(slotId);
      fetchSlots();
    } catch (err) {
      alert('Failed to update slot status.');
    }
  };

  const sections = ['ALL', 'A', 'B', 'VIP', 'EV'];
  const filteredSlots = selectedSection === 'ALL'
    ? slots
    : slots.filter((s) => s.section === selectedSection);

  const getSlotTypeIcon = (type) => {
    switch (type) {
      case 'VIP':
        return <Crown className="w-3.5 h-3.5 text-amber-400" />;
      case 'EV':
        return <Zap className="w-3.5 h-3.5 text-cyan-400" />;
      default:
        return <ParkingSquare className="w-3.5 h-3.5 text-slate-400" />;
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
            <ParkingSquare className="w-6 h-6 text-cyan-400" />
            Parking Grid & Slot Inventory Allocation
          </h1>
          <p className="text-xs text-slate-400">
            Real-time occupancy across Ground Floor (Zone A, VIP, EV) and Basement 1 (Zone B)
          </p>
        </div>

        {/* Section Filter Pills */}
        <div className="flex items-center gap-2 overflow-x-auto">
          {sections.map((sec) => (
            <button
              key={sec}
              onClick={() => setSelectedSection(sec)}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold font-mono transition ${
                selectedSection === sec
                  ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20'
                  : 'bg-slate-900 border border-slate-800 text-slate-400 hover:text-white'
              }`}
            >
              {sec === 'ALL' ? 'All Sections' : `Zone ${sec}`}
            </button>
          ))}
        </div>
      </div>

      {/* Legend Bar */}
      <div className="flex flex-wrap items-center gap-6 p-4 rounded-xl glass-panel text-xs">
        <div className="flex items-center gap-2">
          <span className="w-3 h-3 rounded-full bg-emerald-400"></span>
          <span className="text-slate-300">Available ({slots.filter(s => s.status === 'available').length})</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="w-3 h-3 rounded-full bg-cyan-400"></span>
          <span className="text-slate-300">Occupied ({slots.filter(s => s.status === 'occupied').length})</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="w-3 h-3 rounded-full bg-amber-400"></span>
          <span className="text-slate-300">Maintenance ({slots.filter(s => s.status === 'maintenance').length})</span>
        </div>
      </div>

      {/* Interactive Slot Cards Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-4 md:grid-cols-6 lg:grid-cols-7 gap-3">
        {filteredSlots.map((slot) => {
          const isOccupied = slot.status === 'occupied';
          const isMaint = slot.status === 'maintenance';

          return (
            <div
              key={slot.id}
              className={`p-3.5 rounded-xl border transition flex flex-col justify-between space-y-2 ${
                isOccupied
                  ? 'bg-cyan-500/10 border-cyan-500/30 text-white'
                  : (isMaint ? 'bg-amber-500/10 border-amber-500/30 text-amber-200' : 'bg-slate-900/80 border-emerald-500/20 text-slate-200 hover:border-emerald-400')
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-sm font-extrabold">{slot.slot_number}</span>
                {getSlotTypeIcon(slot.slot_type)}
              </div>

              <div>
                <span className="text-[10px] block text-slate-400">{slot.floor_level}</span>
                <span className="text-[10px] block text-slate-500 font-mono">{slot.distance_meters}m walk</span>
              </div>

              <div className="pt-1 border-t border-slate-800/80 flex items-center justify-between">
                <span className={`text-[10px] font-bold uppercase font-mono ${
                  isOccupied ? 'text-cyan-400' : (isMaint ? 'text-amber-400' : 'text-emerald-400')
                }`}>
                  {slot.status}
                </span>

                <button
                  onClick={() => handleToggleMaintenance(slot.id)}
                  title="Toggle Maintenance Mode"
                  className="text-[10px] text-slate-500 hover:text-white"
                >
                  &#9881;
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};

export default ParkingAllocation;
