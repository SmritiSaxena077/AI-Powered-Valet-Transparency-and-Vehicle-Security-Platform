import React, { useState, useEffect } from 'react';
import { useParams, useNavigate, Link } from 'react-router-dom';
import { ticketService, inspectionService } from '../../services/api';
import {
  Camera, Upload, Eye, CheckCircle2, AlertTriangle,
  ArrowRight, ShieldAlert, ArrowLeft, RefreshCw
} from 'lucide-react';

const CheckOutWizard = () => {
  const { ticketId } = useParams();
  const navigate = useNavigate();
  const [ticket, setTicket] = useState(null);
  const [currentAngle, setCurrentAngle] = useState('front');
  const [uploading, setUploading] = useState(false);
  const [comparing, setComparing] = useState(false);
  const [comparisonResult, setComparisonResult] = useState(null);
  const [message, setMessage] = useState('');
  const [pinInput, setPinInput] = useState('');
  const [completing, setCompleting] = useState(false);

  const loadTicket = async () => {
    try {
      const res = await ticketService.getById(ticketId);
      setTicket(res.data);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadTicket();
  }, [ticketId]);

  const handleCheckoutUpload = async (e) => {
    const file = e.target.files[0];
    if (!file) return;

    setUploading(true);
    setMessage('');
    try {
      const formData = new FormData();
      formData.append('file', file);
      formData.append('phase', 'check_out');
      formData.append('angle', currentAngle);

      await inspectionService.uploadImage(ticketId, formData);
      setMessage(`Checkout photo captured for ${currentAngle.toUpperCase()} view. Now run differential comparison.`);
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to upload checkout photograph.');
    } finally {
      setUploading(false);
    }
  };

  const handleRunComparison = async () => {
    setComparing(true);
    try {
      const res = await inspectionService.compareDamages(ticketId, currentAngle);
      setComparisonResult(res.data);
      setMessage(`Differential comparison finished: ${res.data.total_new_damages} new damage anomalies detected.`);
    } catch (err) {
      alert(err.response?.data?.detail || 'Please upload both Check-In and Check-Out photos for this angle first.');
    } finally {
      setComparing(false);
    }
  };

  const handleFinalizeCheckout = async () => {
    if (ticket.pin_code && pinInput !== ticket.pin_code) {
      alert('Verification PIN does not match the customer\'s digital ticket token.');
      return;
    }
    setCompleting(true);
    try {
      await ticketService.updateStatus(ticketId, { status: 'completed' });
      navigate('/staff/dashboard');
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to finalize checkout.');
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
          <Link to="/staff/dashboard" className="text-xs text-slate-400 hover:text-cyan-400 flex items-center gap-1 mb-1">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Staff Command
          </Link>
          <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
            <Camera className="w-6 h-6 text-emerald-400" />
            Check-Out Verification & Differential Damage Comparison
          </h1>
          <p className="text-xs text-slate-400">
            Compare initial check-in photographs against exit state for {ticket?.vehicle?.make} {ticket?.vehicle?.model} ({ticket?.vehicle?.license_plate})
          </p>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-400">Customer PIN:</span>
          <span className="font-mono font-bold text-white px-2.5 py-1 rounded bg-slate-800 border border-slate-700">
            {ticket?.pin_code || '1234'}
          </span>
        </div>
      </div>

      {message && (
        <div className="p-4 rounded-xl bg-cyan-500/10 border border-cyan-500/30 text-cyan-300 text-xs">
          {message}
        </div>
      )}

      {/* Step 1: Angle selector */}
      <div className="flex items-center gap-2 border-b border-slate-800 pb-2">
        {angles.map((ang) => (
          <button
            key={ang}
            onClick={() => {
              setCurrentAngle(ang);
              setComparisonResult(null);
            }}
            className={`px-4 py-2 rounded-xl text-xs font-bold uppercase transition ${
              currentAngle === ang
                ? 'bg-emerald-500 text-slate-950 shadow-md shadow-emerald-500/20'
                : 'bg-slate-900 border border-slate-800 text-slate-400 hover:text-white'
            }`}
          >
            {ang} Perspective
          </button>
        ))}
      </div>

      {/* Comparison Engine Panel */}
      <div className="p-6 sm:p-8 rounded-2xl glass-panel border border-slate-800 space-y-6">
        <div className="flex items-center justify-between border-b border-slate-800 pb-3">
          <div>
            <span className="text-[11px] font-mono text-emerald-400 uppercase font-semibold">AI Differential Engine</span>
            <h2 className="text-lg font-bold text-white">Compare {currentAngle.toUpperCase()} Perspective</h2>
          </div>
          <div className="flex items-center gap-3">
            <label className="cursor-pointer px-4 py-2 rounded-xl bg-slate-900 border border-slate-700 hover:border-emerald-400 text-xs font-semibold text-slate-200 transition flex items-center gap-1.5">
              <Upload className="w-3.5 h-3.5" />
              {uploading ? 'Uploading...' : `Upload Final ${currentAngle.toUpperCase()} Photo`}
              <input type="file" accept="image/*" onChange={handleCheckoutUpload} className="hidden" />
            </label>

            <button
              onClick={handleRunComparison}
              disabled={comparing}
              className="px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 text-slate-950 font-bold text-xs shadow-md shadow-emerald-500/20 hover:opacity-95 transition disabled:opacity-50 flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${comparing ? 'animate-spin' : ''}`} />
              {comparing ? 'Aligning & Diffing...' : 'Run SSIM Comparison'}
            </button>
          </div>
        </div>

        {/* Comparison Output Display */}
        {comparisonResult ? (
          <div className="space-y-4">
            <div className="rounded-2xl border border-slate-800 overflow-hidden bg-slate-950 p-2">
              <img
                src={comparisonResult.comparison_image_url}
                alt="Comparison side-by-side"
                className="w-full h-auto max-h-[480px] object-contain rounded-xl mx-auto"
              />
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs font-mono">
              <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-500 block uppercase">Structural Similarity (SSIM)</span>
                <span className="text-lg font-bold text-cyan-400">
                  {Math.round(comparisonResult.structural_similarity_score * 100)}% Match
                </span>
              </div>

              <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-500 block uppercase">New Damage Status</span>
                <span className={`text-lg font-bold ${
                  comparisonResult.total_new_damages > 0 ? 'text-rose-400' : 'text-emerald-400'
                }`}>
                  {comparisonResult.total_new_damages > 0
                    ? `${comparisonResult.total_new_damages} New Damage Flagged!`
                    : 'CLEAN RETURN (0 New)'}
                </span>
              </div>

              <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-500 block uppercase">Verification Verdict</span>
                <span className="text-slate-200 block mt-1">
                  {comparisonResult.total_new_damages > 0
                    ? 'Security alert logged. Customer notified.'
                    : 'Safe handover certified.'}
                </span>
              </div>
            </div>
          </div>
        ) : (
          <div className="p-12 text-center text-slate-500 text-xs rounded-xl bg-slate-900/40 border border-slate-800 space-y-2">
            <Eye className="w-8 h-8 mx-auto text-slate-600" />
            <p>Upload checkout photo for {currentAngle.toUpperCase()} view and click 'Run SSIM Comparison'.</p>
            <p className="text-[11px] text-slate-600">
              The engine will align image keypoints using ORB homography and highlight any newly introduced scratches.
            </p>
          </div>
        )}
      </div>

      {/* Step 2: Customer Handover & PIN Finalization */}
      <div className="p-6 sm:p-8 rounded-2xl glass-panel border border-slate-800 space-y-4">
        <h3 className="text-base font-bold text-white">Finalize Handover & Release Parking Slot</h3>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-center">
          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1 font-mono uppercase">
              Customer Verification PIN
            </label>
            <input
              type="text"
              placeholder="Enter PIN from customer's pass"
              value={pinInput}
              onChange={(e) => setPinInput(e.target.value)}
              className="w-full px-4 py-2.5 rounded-xl bg-slate-900 border border-slate-800 focus:border-cyan-400 text-sm font-mono text-white outline-none"
            />
          </div>

          <div className="pt-5">
            <button
              onClick={handleFinalizeCheckout}
              disabled={completing}
              className="w-full py-3 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 text-slate-950 font-bold text-xs shadow-lg shadow-emerald-500/25 hover:opacity-95 transition disabled:opacity-50 flex items-center justify-center gap-2"
            >
              <CheckCircle2 className="w-4 h-4" />
              {completing ? 'Releasing Bay...' : 'Confirm Return & Complete Ticket'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
};

export default CheckOutWizard;
