import React, { useState, useEffect } from 'react';
import { parkingService } from '../../services/api';
import { ParkingSquare, Plus, AlertCircle, CheckCircle2, Zap, Crown } from 'lucide-react';

const ParkingManagement = () => {
  const [slots, setSlots] = useState([]);
  const [stats, setStats] = useState({});
  const [showModal, setShowModal] = useState(false);

  // New slot form
  const [slotNumber, setSlotNumber] = useState('');
  const [section, setSection] = useState('A');
  const [floorLevel, setFloorLevel] = useState('Ground');
  const [slotType, setSlotType] = useState('Standard');
  const [distance, setDistance] = useState(40.0);
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  const loadData = async () => {
    try {
      const [sRes, stRes] = await Promise.all([
        parkingService.getSlots(),
        parkingService.getStats()
      ]);
      setSlots(sRes.data);
      setStats(stRes.data);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  const handleAddSlot = async (e) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      await parkingService.createSlot({
        slot_number: slotNumber.trim().toUpperCase(),
        section,
        floor_level: floorLevel,
        slot_type: slotType,
        distance_meters: parseFloat(distance)
      });
      setShowModal(false);
      setSlotNumber('');
      loadData();
    } catch (err) {
      setError(err.response?.data?.detail || 'Failed to add slot.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
            <ParkingSquare className="w-6 h-6 text-cyan-400" />
            Parking Capacity & Bay Inventory
          </h1>
          <p className="text-xs text-slate-400">
            Configure parking zones, VIP spaces, EV charging stations, and occupancy thresholds
          </p>
        </div>

        <button
          onClick={() => setShowModal(true)}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-xs shadow-lg shadow-cyan-500/20 hover:opacity-95 transition"
        >
          <Plus className="w-4 h-4" /> Add Parking Slot
        </button>
      </div>

      {/* KPI Row */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
        <div className="p-4 rounded-xl glass-panel space-y-1">
          <span className="text-[11px] font-mono text-slate-500 uppercase">Total Capacity</span>
          <p className="text-2xl font-extrabold text-white font-mono">{stats.total_slots || 0}</p>
        </div>
        <div className="p-4 rounded-xl glass-panel space-y-1">
          <span className="text-[11px] font-mono text-slate-500 uppercase">Occupied Bays</span>
          <p className="text-2xl font-extrabold text-cyan-400 font-mono">{stats.occupied_slots || 0}</p>
        </div>
        <div className="p-4 rounded-xl glass-panel space-y-1">
          <span className="text-[11px] font-mono text-slate-500 uppercase">Available Bays</span>
          <p className="text-2xl font-extrabold text-emerald-400 font-mono">{stats.available_slots || 0}</p>
        </div>
        <div className="p-4 rounded-xl glass-panel space-y-1">
          <span className="text-[11px] font-mono text-slate-500 uppercase">Occupancy Rate</span>
          <p className="text-2xl font-extrabold text-purple-400 font-mono">{stats.occupancy_rate_pct || 0}%</p>
        </div>
      </div>

      {/* Slots Table */}
      <div className="rounded-2xl glass-panel border border-slate-800 overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/80 border-b border-slate-800 text-slate-400 font-mono uppercase">
              <tr>
                <th className="py-3.5 px-4">Slot Number</th>
                <th className="py-3.5 px-4">Section Zone</th>
                <th className="py-3.5 px-4">Floor Level</th>
                <th className="py-3.5 px-4">Slot Type</th>
                <th className="py-3.5 px-4">Walking Distance</th>
                <th className="py-3.5 px-4">Live Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {slots.map((s) => (
                <tr key={s.id} className="hover:bg-slate-850/50 transition">
                  <td className="py-3.5 px-4 font-mono font-bold text-cyan-400">{s.slot_number}</td>
                  <td className="py-3.5 px-4 font-semibold text-white">Zone {s.section}</td>
                  <td className="py-3.5 px-4 text-slate-400">{s.floor_level}</td>
                  <td className="py-3.5 px-4">
                    <span className="px-2 py-0.5 rounded text-[10px] uppercase font-semibold bg-slate-800 text-slate-300">
                      {s.slot_type}
                    </span>
                  </td>
                  <td className="py-3.5 px-4 font-mono text-slate-400">{s.distance_meters} meters</td>
                  <td className="py-3.5 px-4 font-mono uppercase font-bold text-[11px]">
                    <span className={s.status === 'occupied' ? 'text-cyan-400' : (s.status === 'available' ? 'text-emerald-400' : 'text-amber-400')}>
                      {s.status}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Add Slot Modal */}
      {showModal && (
        <div className="fixed inset-0 bg-black/70 backdrop-blur-sm z-50 flex items-center justify-center p-4">
          <div className="w-full max-w-md p-6 sm:p-8 rounded-2xl glass-panel-glow border border-slate-700 space-y-6">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h3 className="text-lg font-bold text-white flex items-center gap-2">
                <ParkingSquare className="w-5 h-5 text-cyan-400" />
                Add Parking Slot
              </h3>
              <button onClick={() => setShowModal(false)} className="text-slate-400 hover:text-white">&times;</button>
            </div>

            {error && (
              <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-400 text-xs flex items-center gap-2">
                <AlertCircle className="w-4 h-4 flex-shrink-0" />
                <span>{error}</span>
              </div>
            )}

            <form onSubmit={handleAddSlot} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-300 mb-1 uppercase font-mono">Slot Identifier</label>
                <input
                  type="text"
                  required
                  placeholder="e.g. VIP-05, C-301"
                  value={slotNumber}
                  onChange={(e) => setSlotNumber(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-sm font-mono text-white outline-none focus:border-cyan-400"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1 uppercase font-mono">Zone Section</label>
                  <select
                    value={section}
                    onChange={(e) => setSection(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-white outline-none focus:border-cyan-400"
                  >
                    <option value="A">Zone A</option>
                    <option value="B">Zone B</option>
                    <option value="C">Zone C</option>
                    <option value="VIP">VIP Zone</option>
                    <option value="EV">EV Zone</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1 uppercase font-mono">Floor Level</label>
                  <select
                    value={floorLevel}
                    onChange={(e) => setFloorLevel(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-white outline-none focus:border-cyan-400"
                  >
                    <option value="Ground">Ground Level</option>
                    <option value="Basement 1">Basement 1</option>
                    <option value="Basement 2">Basement 2</option>
                    <option value="Rooftop">Rooftop Covered</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1 uppercase font-mono">Slot Type</label>
                  <select
                    value={slotType}
                    onChange={(e) => setSlotType(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-white outline-none focus:border-cyan-400"
                  >
                    <option value="Standard">Standard</option>
                    <option value="VIP">VIP Covered</option>
                    <option value="EV">EV Supercharger</option>
                    <option value="Oversized">Oversized SUV</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-semibold text-slate-300 mb-1 uppercase font-mono">Distance (Meters)</label>
                  <input
                    type="number"
                    min="5"
                    max="500"
                    value={distance}
                    onChange={(e) => setDistance(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-white outline-none focus:border-cyan-400 font-mono"
                  />
                </div>
              </div>

              <div className="flex items-center justify-end gap-3 pt-3">
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  className="px-4 py-2 rounded-xl bg-slate-800 text-xs font-semibold text-slate-300"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={submitting}
                  className="px-6 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-xs shadow-md shadow-cyan-500/20"
                >
                  {submitting ? 'Creating...' : 'Save Slot'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default ParkingManagement;
