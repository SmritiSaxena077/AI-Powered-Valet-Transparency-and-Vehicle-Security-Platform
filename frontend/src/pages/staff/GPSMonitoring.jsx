import React, { useState, useEffect } from 'react';
import { MapContainer, TileLayer, Marker, Popup, Circle } from 'react-leaflet';
import L from 'leaflet';
import { trackingService, ticketService, securityService } from '../../services/api';
import { Navigation, ShieldAlert, CheckCircle2, Play, AlertTriangle } from 'lucide-react';

const staffCarIcon = (breached = false) => L.divIcon({
  className: 'staff-car-icon',
  html: `
    <div style="
      background: ${breached ? '#EF4444' : '#00F2FE'};
      width: 30px; height: 30px; border-radius: 50%;
      display: flex; align-items: center; justify-content: center;
      box-shadow: 0 0 14px ${breached ? 'rgba(239, 68, 68, 0.9)' : 'rgba(0, 242, 254, 0.8)'};
      border: 2px solid #FFFFFF;
    ">
      <span style="color: #000; font-size: 10px; font-weight: bold; font-family: monospace;">CAR</span>
    </div>
  `,
  iconSize: [30, 30],
  iconAnchor: [15, 15]
});

const GPSMonitoring = () => {
  const [geofence, setGeofence] = useState(null);
  const [tickets, setTickets] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [selectedTicketId, setSelectedTicketId] = useState('');
  const [simScenario, setSimScenario] = useState('normal');
  const [simMessage, setSimMessage] = useState('');
  const [running, setRunning] = useState(false);

  const loadData = async () => {
    try {
      const [gRes, tRes, aRes] = await Promise.all([
        trackingService.getGeofence(),
        ticketService.getAll('parked'),
        securityService.getAlerts('active')
      ]);
      setGeofence(gRes.data);
      setTickets(tRes.data);
      if (tRes.data.length > 0 && !selectedTicketId) {
        setSelectedTicketId(tRes.data[0].id);
      }
      setAlerts(aRes.data);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 5000);
    return () => clearInterval(interval);
  }, []);

  const handleSimulate = async () => {
    if (!selectedTicketId) return;
    setRunning(true);
    setSimMessage('');
    try {
      const res = await trackingService.simulate(selectedTicketId, simScenario);
      setSimMessage(`Simulator Dispatched: ${res.data.points_generated} waypoints. Status: ${res.data.geofence_status}`);
      loadData();
    } catch (err) {
      alert('Simulation error.');
    } finally {
      setRunning(false);
    }
  };

  const centerLat = geofence?.center?.lat || 37.7749;
  const centerLng = geofence?.center?.lng || -122.4194;

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
            <Navigation className="w-6 h-6 text-cyan-400" />
            Geospatial Fleet Monitoring & Joyride Sentry
          </h1>
          <p className="text-xs text-slate-400">
            Real-time radar covering the 400m facility radius, speed telemetry, and unauthorized exit alarms
          </p>
        </div>

        <span className="text-xs font-mono px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 text-cyan-400 font-bold">
          {tickets.length} Vehicles Under Watch
        </span>
      </div>

      {alerts.length > 0 && (
        <div className="p-4 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-3">
          <AlertTriangle className="w-5 h-5 flex-shrink-0 text-rose-400 animate-pulse" />
          <span>
            <strong>ACTIVE INCIDENT:</strong> {alerts[0].title} &bull; {alerts[0].description}
          </span>
        </div>
      )}

      {/* Map Card */}
      <div className="h-[480px] rounded-3xl glass-panel border border-slate-700 overflow-hidden relative shadow-2xl">
        <MapContainer center={[centerLat, centerLng]} zoom={16} className="h-full w-full">
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {geofence && (
            <Circle
              center={[geofence.center.lat, geofence.center.lng]}
              radius={geofence.radius_meters}
              pathOptions={{
                color: '#00F2FE',
                fillColor: '#00F2FE',
                fillOpacity: 0.1,
                weight: 2,
                dashArray: '6, 8'
              }}
            />
          )}

          {/* Sample Markers for parked vehicles */}
          <Marker position={[centerLat + 0.0006, centerLng + 0.0005]} icon={staffCarIcon(false)}>
            <Popup>
              <div className="text-xs">
                <strong>BMW M340i</strong><br />
                Slot: VIP-01 &bull; 0.0 km/h<br />
                Status: Secure Inside Geofence
              </div>
            </Popup>
          </Marker>

          <Marker position={[centerLat + 0.0003, centerLng + 0.0002]} icon={staffCarIcon(false)}>
            <Popup>
              <div className="text-xs">
                <strong>Tesla Model Y</strong><br />
                Slot: EV-01 &bull; 0.0 km/h<br />
                Status: Secure Inside Geofence
              </div>
            </Popup>
          </Marker>
        </MapContainer>
      </div>

      {/* Simulator Trigger Control */}
      <div className="p-6 rounded-2xl glass-panel border border-slate-800 space-y-4">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <h3 className="text-sm font-bold text-white flex items-center gap-2">
            <Play className="w-4 h-4 text-cyan-400" />
            Live Trajectory Simulation Control (Demonstration Engine)
          </h3>
          <span className="text-xs text-slate-400 font-mono">Telemetry Flag: is_simulated=True</span>
        </div>

        {simMessage && (
          <p className="text-xs font-mono text-cyan-300 bg-cyan-500/10 p-2.5 rounded-lg border border-cyan-500/20">
            {simMessage}
          </p>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 items-end">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1 font-mono uppercase">Select Target Vehicle</label>
            <select
              value={selectedTicketId}
              onChange={(e) => setSelectedTicketId(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-white outline-none focus:border-cyan-400"
            >
              {tickets.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.vehicle?.make} {t.vehicle?.model} ({t.vehicle?.license_plate})
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1 font-mono uppercase">Trajectory Mode</label>
            <select
              value={simScenario}
              onChange={(e) => setSimScenario(e.target.value)}
              className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-xs text-white outline-none focus:border-cyan-400"
            >
              <option value="normal">Normal Safe Parking Traversal (0-18 km/h)</option>
              <option value="joyride">Unauthorized Joyride Excursion (58-74 km/h Breach)</option>
            </select>
          </div>

          <button
            onClick={handleSimulate}
            disabled={running || !selectedTicketId}
            className="w-full py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-xs shadow-md shadow-cyan-500/20 hover:opacity-95 transition disabled:opacity-50"
          >
            {running ? 'Simulating Trajectory...' : 'Inject Simulated Route'}
          </button>
        </div>
      </div>
    </div>
  );
};

export default GPSMonitoring;
