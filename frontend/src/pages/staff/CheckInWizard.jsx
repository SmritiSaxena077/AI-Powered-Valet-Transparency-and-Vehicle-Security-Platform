import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { ticketService, inspectionService, parkingService } from '../../services/api';
import {
  Camera, Upload, Eye, CheckCircle2, AlertCircle,
  ParkingSquare, ArrowRight, ShieldCheck, Sparkles, ArrowLeft
} from 'lucide-react';

const CheckInWizard = () => {
  const { ticketId } = useParams();
  const navigate = useNavigate();
  const [ticket, setTicket] = useState(null);
  const [availableSlots, setAvailableSlots] = useState([]);
  const [selectedSlot, setSelectedSlot] = useState('');
  const [currentAngle, setCurrentAngle] = useState('front');
  const [uploadedAngles, setUploadedAngles] = useState({});
  const [scanning, setScanning] = useState(false);
  const [completing, setCompleting] = useState(false);
  const [message, setMessage] = useState('');

  const loadData = async () => {
    try {
      const [tRes, sRes, repRes] = await Promise.all([
        ticketService.getById(ticketId),
        parkingService.getSlots(null, 'available'),
        inspectionService.getReport(ticketId)
      ]);
      setTicket(tRes.data);
      setAvailableSlots(sRes.data);
      if (sRes.data.length > 0) setSelectedSlot(sRes.data[0].id);

      // Pre-fill existing uploaded angles
      const angleMap = {};
      repRes.data.images?.forEach((img) => {
        if (img.phase === 'check_in') {
          angleMap[img.angle] = {
            url: img.url,
            damages: repRes.data.damage_reports?.filter((d) => d.angle === img.angle && d.phase === 'check_in') || []
          };
        }
      });
      setUploadedAngles(angleMap);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadData();
  }, [ticketId]);

  const handleFileUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    setScanning(true);
    setMessage('');
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('phase', 'check_in');
      formData.append('angle', currentAngle);

      const res = await inspectionService.uploadImage(ticketId, formData);
      setUploadedAngles((prev) => ({
        ...prev,
        [currentAngle]: {
          url: res.data.annotated_image_path || res.data.file_path,
          damages: res.data.damages || []
        }
      }));
      setMessage(`AI Scan complete for ${currentAngle.toUpperCase()} view: ${res.data.damages_found_count} damage items logged.`);
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to analyze photograph.');
    } finally {
      setScanning(false);
    }
  };

  const handleCompleteCheckIn = async () => {
    if (!selectedSlot) {
      alert('Please assign a parking slot for this vehicle.');
      return;
    }
    setCompleting(true);
    try {
      // 1. Assign slot and mark parked
      await ticketService.assignSlot(ticketId, { slot_id: parseInt(selectedSlot) });
      navigate('/staff/dashboard');
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to complete check-in.');
    } finally {
      setCompleting(false);
    }
  };

  const angles = ['front', 'rear', 'left', 'right'];

  return (
    <div className="space-y-6 max-w-5xl mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <Link to="/staff/incoming" className="text-xs text-slate-400 hover:text-cyan-400 flex items-center gap-1 mb-1">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Incoming Queue
          </Link>
          <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
            <Camera className="w-6 h-6 text-cyan-400" />
            Check-In AI Inspection & Slot Allocation
          </h1>
          <p className="text-xs text-slate-400">
            Ticket <strong className="text-cyan-400 font-mono">{ticket?.ticket_uuid}</strong> &bull; Vehicle: {ticket?.vehicle?.make} {ticket?.vehicle?.model} ({ticket?.vehicle?.license_plate})
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs font-mono">
          <span className="text-slate-400">Owner:</span>
          <span className="font-bold text-white">{ticket?.customer?.full_name}</span>
        </div>
      </div>

      {message && (
        <div className="p-4 rounded-xl bg-cyan-500/10 border border-cyan-500/30 text-cyan-300 text-xs flex items-center gap-2">
          <Sparkles className="w-4 h-4 flex-shrink-0" />
          <span>{message}</span>
        </div>
      )}

      {/* Step 1: 4-Angle Multi-Camera Condition Scan */}
      <div className="p-6 sm:p-8 rounded-2xl glass-panel border border-slate-800 space-y-6">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div>
            <span className="text-[11px] font-mono text-cyan-400 uppercase font-semibold">Step 1 of 2</span>
            <h2 className="text-lg font-bold text-white">4-Angle Visual Condition Scan</h2>
          </div>
          <span className="text-xs text-slate-400">
            {Object.keys(uploadedAngles).length}/4 Angles Analyzed
          </span>
        </div>

        {/* Angle Tabs */}
        <div className="grid grid-cols-4 gap-2">
          {angles.map((ang) => {
            const isDone = !!uploadedAngles[ang];
            return (
              <button
                key={ang}
                onClick={() => setCurrentAngle(ang)}
                className={`py-3 px-2 rounded-xl text-xs font-bold uppercase transition text-center flex flex-col items-center gap-1 ${
                  currentAngle === ang
                    ? 'bg-cyan-500 text-slate-950 shadow-md shadow-cyan-500/20'
                    : (isDone ? 'bg-slate-900 border border-emerald-500/30 text-emerald-400' : 'bg-slate-900 border border-slate-800 text-slate-400 hover:text-white')
                }`}
              >
                <span>{ang} View</span>
                {isDone ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
                ) : (
                  <span className="text-[10px] text-slate-500 font-mono">Pending</span>
                )}
              </button>
            );
          })}
        </div>

        {/* Upload & AI Scan Workspace for Active Angle */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-6 items-center">
          {/* Left: Upload Dropzone or Current Image */}
          <div className="rounded-2xl glass-panel border border-dashed border-slate-700 min-h-[260px] flex flex-col items-center justify-center p-6 text-center relative overflow-hidden bg-slate-950">
            {uploadedAngles[currentAngle] ? (
              <div className="space-y-3 w-full">
                <img
                  src={uploadedAngles[currentAngle].url}
                  alt={`${currentAngle} view`}
                  className="w-full h-48 object-contain rounded-xl mx-auto"
                />
                <label className="cursor-pointer inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-700 text-xs text-slate-300 hover:text-white transition">
                  <Upload className="w-3.5 h-3.5" /> Replace Photo
                  <input type="file" accept="image/*" onChange={handleFileUpload} className="hidden" />
                </label>
              </div>
            ) : (
              <div className="space-y-3">
                <div className="w-12 h-12 rounded-xl bg-cyan-500/10 text-cyan-400 flex items-center justify-center mx-auto border border-cyan-500/20">
                  <Camera className="w-6 h-6" />
                </div>
                <div>
                  <p className="text-sm font-bold text-white">Capture or Upload {currentAngle.toUpperCase()} Photo</p>
                  <p className="text-xs text-slate-400">JPG, PNG, or WEBP &bull; High resolution recommended</p>
                </div>
                <label className="cursor-pointer inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-xs shadow-md shadow-cyan-500/20 hover:opacity-95 transition">
                  <Upload className="w-4 h-4" />
                  {scanning ? 'Running AI Scan...' : `Upload & Scan ${currentAngle.toUpperCase()}`}
                  <input type="file" accept="image/*" disabled={scanning} onChange={handleFileUpload} className="hidden" />
                </label>
              </div>
            )}
          </div>

          {/* Right: Detected Damage Items for Active Angle */}
          <div className="space-y-3">
            <h4 className="text-xs font-mono uppercase text-slate-400 font-semibold">
              AI Damage Inspection Report ({currentAngle.toUpperCase()})
            </h4>

            {uploadedAngles[currentAngle]?.damages?.length > 0 ? (
              <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                {uploadedAngles[currentAngle].damages.map((d, i) => (
                  <div key={i} className="p-3 rounded-xl bg-slate-900/80 border border-slate-800 text-xs space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-white uppercase font-mono">{d.damage_type}</span>
                      <span className="px-2 py-0.5 rounded text-[10px] uppercase font-semibold bg-amber-500/20 text-amber-300">
                        {d.severity}
                      </span>
                    </div>
                    <p className="text-slate-400 text-[11px]">
                      Confidence: {Math.round(d.confidence_score * 100)}% &bull; Bounding Box: [{d.bounding_box?.x}, {d.bounding_box?.y}, {d.bounding_box?.w}, {d.bounding_box?.h}]
                    </p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="p-6 rounded-xl bg-slate-900/40 border border-slate-800 text-center text-xs text-slate-500">
                {uploadedAngles[currentAngle]
                  ? 'Zero scratches or damage detected on this panel. Vehicle is in pristine condition.'
                  : `Please capture or upload ${currentAngle} perspective to execute AI inspection scan.`}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Step 2: Slot Allocation & Attendant Confirmation */}
      <div className="p-6 sm:p-8 rounded-2xl glass-panel border border-slate-800 space-y-6">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div>
            <span className="text-[11px] font-mono text-cyan-400 uppercase font-semibold">Step 2 of 2</span>
            <h2 className="text-lg font-bold text-white">Assign Designated Parking Bay</h2>
          </div>
          <span className="text-xs text-emerald-400 font-semibold flex items-center gap-1">
            <ParkingSquare className="w-4 h-4" />
            {availableSlots.length} Slots Available
          </span>
        </div>

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
          {availableSlots.slice(0, 8).map((slot) => (
            <div
              key={slot.id}
              onClick={() => setSelectedSlot(slot.id)}
              className={`p-3.5 rounded-xl border cursor-pointer transition text-left space-y-1 ${
                selectedSlot === slot.id
                  ? 'bg-cyan-500/20 border-cyan-400 text-white shadow-lg shadow-cyan-500/15'
                  : 'bg-slate-900 border-slate-800 text-slate-300 hover:border-slate-700'
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-sm font-bold">{slot.slot_number}</span>
                <span className="text-[10px] font-semibold uppercase px-1.5 py-0.2 rounded bg-slate-800 text-slate-400">
                  {slot.slot_type}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">{slot.floor_level} &bull; Zone {slot.section}</p>
              <p className="text-[10px] text-cyan-400 font-mono">{slot.distance_meters}m walk</p>
            </div>
          ))}
        </div>

        <div className="pt-4 border-t border-slate-800 flex items-center justify-between gap-4">
          <p className="text-xs text-slate-400">
            Confirming check-in will lock initial condition records, activate geofence GPS sentry, and notify the customer.
          </p>

          <button
            onClick={handleCompleteCheckIn}
            disabled={completing || !selectedSlot}
            className="px-8 py-3.5 rounded-xl bg-gradient-to-r from-emerald-400 via-teal-500 to-cyan-500 text-slate-950 font-extrabold text-sm shadow-xl shadow-emerald-500/20 hover:opacity-95 transition disabled:opacity-50 flex items-center gap-2"
          >
            {completing ? 'Assigning Bay & Finalizing...' : 'Complete Check-In & Park Vehicle'}
            <ArrowRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
};

export default CheckInWizard;
