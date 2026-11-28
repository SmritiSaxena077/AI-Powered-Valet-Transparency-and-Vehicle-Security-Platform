import React, { useState, useEffect, useRef } from 'react';
import { useParams, Link } from 'react-router-dom';
import { inspectionService, ticketService } from '../../services/api';
import {
  Eye, Shield, AlertTriangle, CheckCircle2, Camera, ArrowLeft,
  Upload, Video, X, RefreshCw, Sparkles, Lock
} from 'lucide-react';

const InspectionReport = () => {
  const { ticketId } = useParams();
  const [report, setReport] = useState(null);
  const [ticket, setTicket] = useState(null);
  const [selectedAngle, setSelectedAngle] = useState('front');
  const [selectedPhase, setSelectedPhase] = useState('check_in');
  const [loading, setLoading] = useState(true);

  // Camera permission & live capture states
  const [showPermissionModal, setShowPermissionModal] = useState(false);
  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState('');
  const [capturedBlob, setCapturedBlob] = useState(null);
  const [capturedPreview, setCapturedPreview] = useState('');
  const [uploading, setUploading] = useState(false);
  const [scanMessage, setScanMessage] = useState(null);
  const [facingMode, setFacingMode] = useState('environment');

  const videoRef = useRef(null);
  const canvasRef = useRef(null);
  const streamRef = useRef(null);
  const fileInputRef = useRef(null);

  const loadData = async () => {
    try {
      const [rRes, tRes] = await Promise.all([
        inspectionService.getReport(ticketId),
        ticketService.getById(ticketId)
      ]);
      setReport(rRes.data);
      setTicket(tRes.data);
    } catch (err) {
      console.error(err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
    return () => stopCameraStream();
  }, [ticketId]);

  const stopCameraStream = () => {
    if (streamRef.current) {
      streamRef.current.getTracks().forEach((track) => track.stop());
      streamRef.current = null;
    }
    setCameraActive(false);
  };

  const requestCameraPermission = () => {
    setCameraError('');
    setCapturedBlob(null);
    setCapturedPreview('');
    setShowPermissionModal(true);
  };

  const startCamera = async (mode = facingMode) => {
    setShowPermissionModal(false);
    setCameraError('');
    stopCameraStream();

    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      setCameraError('Camera API is not supported in this browser or requires HTTPS/localhost.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: mode, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false
      });
      streamRef.current = stream;
      setCameraActive(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = stream;
          videoRef.current.play().catch(() => {});
        }
      }, 100);
    } catch (err) {
      setCameraActive(false);
      if (err.name === 'NotAllowedError' || err.name === 'PermissionDeniedError') {
        setCameraError('Camera permission was denied. Please allow camera access in your browser settings or upload a photo from your device.');
      } else {
        setCameraError(`Unable to access camera (${err.message || 'No camera detected'}). You can still upload a photo file below.`);
      }
    }
  };

  const handleSwitchCamera = () => {
    const nextMode = facingMode === 'environment' ? 'user' : 'environment';
    setFacingMode(nextMode);
    if (cameraActive) {
      startCamera(nextMode);
    }
  };

  const captureSnapshot = () => {
    if (!videoRef.current || !canvasRef.current) return;
    const video = videoRef.current;
    const canvas = canvasRef.current;
    canvas.width = video.videoWidth || 1280;
    canvas.height = video.videoHeight || 720;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);

    canvas.toBlob((blob) => {
      if (blob) {
        setCapturedBlob(blob);
        setCapturedPreview(URL.createObjectURL(blob));
        stopCameraStream();
      }
    }, 'image/jpeg', 0.92);
  };

  const handleUploadFileOrCapture = async (fileToUpload) => {
    const targetFile = fileToUpload || (capturedBlob ? new File([capturedBlob], `capture_${selectedAngle}_${Date.now()}.jpg`, { type: 'image/jpeg' }) : null);
    if (!targetFile) return;

    setUploading(true);
    setScanMessage(null);
    try {
      const formData = new FormData();
      formData.append('phase', selectedPhase);
      formData.append('angle', selectedAngle);
      formData.append('file', targetFile);

      const res = await inspectionService.uploadImage(ticketId, formData);
      setScanMessage({
        type: res.data.damages_found_count > 0 ? 'warning' : 'success',
        text: `${res.data.message} (${res.data.damages_found_count} damage item(s) detected via ${res.data.detection_mode || 'AI CV'}).`
      });
      setCapturedBlob(null);
      setCapturedPreview('');
      await loadData();
    } catch (err) {
      setScanMessage({
        type: 'error',
        text: err.response?.data?.detail || 'Failed to upload inspection image.'
      });
    } finally {
      setUploading(false);
    }
  };

  const handleFileSelected = (e) => {
    const file = e.target.files?.[0];
    if (file) {
      handleUploadFileOrCapture(file);
    }
  };

  if (loading) {
    return <div className="text-center py-20 text-slate-500 font-mono text-sm">Loading AI Condition Report...</div>;
  }

  const currentImages = report?.images?.filter((img) => img.angle === selectedAngle) || [];
  const activeImage = currentImages.find((img) => img.phase === selectedPhase) || currentImages[0];
  const activeDamages = report?.damage_reports?.filter(
    (dr) => dr.angle === selectedAngle && dr.phase === selectedPhase
  ) || [];

  const newDamages = report?.damage_reports?.filter((dr) => dr.is_new_damage) || [];

  return (
    <div className="space-y-6">
      {/* Camera Permission Consent Modal */}
      {showPermissionModal && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="max-w-md w-full bg-white rounded-3xl border border-slate-200 shadow-2xl p-6 space-y-5 animate-in fade-in zoom-in-95">
            <div className="flex items-start justify-between">
              <div className="w-12 h-12 rounded-2xl bg-sky-50 border border-sky-200 flex items-center justify-center text-sky-600">
                <Camera className="w-6 h-6" />
              </div>
              <button
                onClick={() => setShowPermissionModal(false)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700 hover:bg-slate-100 transition"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="space-y-2">
              <h3 className="text-lg font-extrabold text-slate-900">Allow Camera Access?</h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                Are you ready to grant camera access so <strong>ValetAI</strong> can capture a live inspection photo for the{' '}
                <span className="font-semibold text-sky-700 uppercase">{selectedAngle} View</span> ({selectedPhase.replace('_', '-')})?
              </p>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-50 border border-slate-200 flex items-start gap-2.5 text-xs text-slate-600">
              <Lock className="w-4 h-4 text-emerald-600 flex-shrink-0 mt-0.5" />
              <span>
                Your camera stream stays private in your browser until you click <strong>Capture Photo</strong>. Captured images are timestamped and analyzed for vehicle condition verification.
              </span>
            </div>

            <div className="flex items-center gap-3 pt-1">
              <button
                onClick={() => setShowPermissionModal(false)}
                className="flex-1 py-2.5 rounded-xl border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-bold transition"
              >
                Not Now
              </button>
              <button
                onClick={() => startCamera(facingMode)}
                className="flex-1 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 hover:opacity-95 text-white text-xs font-bold shadow-md shadow-sky-500/20 transition flex items-center justify-center gap-1.5"
              >
                <Camera className="w-3.5 h-3.5" />
                Yes, Allow Camera
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <Link to="/customer/dashboard" className="text-xs text-slate-500 hover:text-sky-600 flex items-center gap-1 mb-1 font-medium">
            <ArrowLeft className="w-3.5 h-3.5" /> Back to Dashboard
          </Link>
          <h1 className="text-2xl font-extrabold text-slate-900 flex items-center gap-2">
            <Eye className="w-6 h-6 text-sky-600" />
            Automated Vehicle Condition Assessment
          </h1>
          <p className="text-xs text-slate-500">
            Multi-angle computer vision inspection records for {report?.vehicle?.make} {report?.vehicle?.model} ({report?.vehicle?.plate})
          </p>
        </div>

        <div>
          {newDamages.length > 0 ? (
            <div className="px-4 py-2 rounded-xl bg-rose-50 border border-rose-200 text-rose-700 text-xs font-bold flex items-center gap-2 shadow-sm">
              <AlertTriangle className="w-4 h-4" />
              {newDamages.length} NEW DAMAGE ANOMALIES FLAGGED AT CHECKOUT
            </div>
          ) : (
            <div className="px-4 py-2 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-700 text-xs font-bold flex items-center gap-2 shadow-sm">
              <CheckCircle2 className="w-4 h-4" />
              PRE-EXISTING CONDITION CERTIFIED &amp; VERIFIED
            </div>
          )}
        </div>
      </div>

      {/* Scan / Camera Status Alerts */}
      {scanMessage && (
        <div className={`p-4 rounded-2xl border text-xs font-medium flex items-center justify-between ${
          scanMessage.type === 'success'
            ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
            : scanMessage.type === 'warning'
            ? 'bg-amber-50 border-amber-200 text-amber-800'
            : 'bg-rose-50 border-rose-200 text-rose-800'
        }`}>
          <div className="flex items-center gap-2">
            <Sparkles className="w-4 h-4 flex-shrink-0" />
            <span>{scanMessage.text}</span>
          </div>
          <button onClick={() => setScanMessage(null)} className="text-slate-400 hover:text-slate-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {cameraError && (
        <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-800 text-xs flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 flex-shrink-0 text-amber-600" />
            <span>{cameraError}</span>
          </div>
          <button onClick={() => setCameraError('')} className="text-amber-600 hover:text-amber-900">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Angle Selector Tabs */}
      <div className="flex items-center justify-between flex-wrap gap-3 border-b border-slate-200 pb-3">
        <div className="flex items-center gap-2 overflow-x-auto">
          {['front', 'rear', 'left', 'right'].map((angle) => {
            const count = report?.damage_reports?.filter((dr) => dr.angle === angle).length || 0;
            return (
              <button
                key={angle}
                onClick={() => setSelectedAngle(angle)}
                className={`px-4 py-2 rounded-xl text-xs font-bold uppercase transition flex items-center gap-2 ${
                  selectedAngle === angle
                    ? 'bg-sky-600 text-white shadow-md shadow-sky-500/20'
                    : 'bg-white text-slate-600 hover:text-slate-900 border border-slate-200 hover:border-slate-300'
                }`}
              >
                <span>{angle} View</span>
                {count > 0 && (
                  <span className={`px-1.5 py-0.5 rounded-full text-[10px] ${
                    selectedAngle === angle ? 'bg-white/20 text-white' : 'bg-slate-100 text-slate-700'
                  }`}>
                    {count}
                  </span>
                )}
              </button>
            );
          })}
        </div>

        {/* Camera & Upload Action Controls */}
        <div className="flex items-center gap-2">
          <input
            ref={fileInputRef}
            type="file"
            accept="image/jpeg,image/png,image/webp"
            className="hidden"
            onChange={handleFileSelected}
          />
          <button
            onClick={requestCameraPermission}
            className="px-4 py-2 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 text-white text-xs font-bold shadow-md shadow-sky-500/20 hover:opacity-95 transition flex items-center gap-1.5"
          >
            <Camera className="w-3.5 h-3.5" />
            Use Live Camera
          </button>
          <button
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading}
            className="px-3.5 py-2 rounded-xl bg-white border border-slate-200 hover:border-sky-300 text-slate-700 text-xs font-semibold transition flex items-center gap-1.5"
          >
            <Upload className="w-3.5 h-3.5 text-sky-600" />
            Upload Photo
          </button>
        </div>
      </div>

      {/* Main Inspection Viewer */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left 2 Cols: Image / Camera Display & Phase Toggle */}
        <div className="lg:col-span-2 space-y-4">
          <div className="p-4 rounded-2xl glass-panel flex items-center justify-between">
            <div className="flex items-center gap-2">
              <button
                onClick={() => setSelectedPhase('check_in')}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  selectedPhase === 'check_in'
                    ? 'bg-sky-50 text-sky-700 border border-sky-200'
                    : 'text-slate-500 hover:text-slate-900'
                }`}
              >
                Check-In Handover Inspection
              </button>
              <button
                onClick={() => setSelectedPhase('check_out')}
                className={`px-3 py-1.5 rounded-lg text-xs font-semibold transition ${
                  selectedPhase === 'check_out'
                    ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                    : 'text-slate-500 hover:text-slate-900'
                }`}
              >
                Check-Out Return Inspection
              </button>
            </div>

            <span className="text-[11px] font-mono text-slate-500 uppercase">
              Angle: {selectedAngle.toUpperCase()}
            </span>
          </div>

          {/* Image / Live Camera Frame */}
          <div className="rounded-2xl glass-panel-glow overflow-hidden relative min-h-[380px] flex flex-col items-center justify-center bg-slate-100/70">
            <canvas ref={canvasRef} className="hidden" />

            {cameraActive ? (
              <div className="w-full relative bg-slate-900">
                <video
                  ref={videoRef}
                  autoPlay
                  playsInline
                  muted
                  className="w-full max-h-[460px] object-cover"
                />
                {/* Viewfinder framing guide */}
                <div className="absolute inset-4 border-2 border-dashed border-sky-400/70 rounded-xl pointer-events-none flex items-start justify-between p-3">
                  <span className="px-2.5 py-1 rounded bg-slate-900/70 text-sky-300 text-[10px] font-mono uppercase">
                    LIVE CAMERA &bull; {selectedAngle} VIEW
                  </span>
                  <span className="px-2.5 py-1 rounded bg-emerald-500/80 text-white text-[10px] font-mono">
                    CAMERA READY
                  </span>
                </div>

                {/* Camera Controls Bar */}
                <div className="p-4 bg-white border-t border-slate-200 flex items-center justify-center gap-3">
                  <button
                    onClick={handleSwitchCamera}
                    className="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-semibold flex items-center gap-1.5 transition"
                  >
                    <RefreshCw className="w-3.5 h-3.5" />
                    Flip Camera
                  </button>
                  <button
                    onClick={captureSnapshot}
                    className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 text-white text-xs font-extrabold shadow-lg shadow-sky-500/25 flex items-center gap-2 transition hover:scale-[1.02]"
                  >
                    <Camera className="w-4 h-4" />
                    Capture Photo
                  </button>
                  <button
                    onClick={stopCameraStream}
                    className="px-3.5 py-2 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold flex items-center gap-1.5 transition"
                  >
                    <X className="w-3.5 h-3.5" />
                    Cancel
                  </button>
                </div>
              </div>
            ) : capturedPreview ? (
              <div className="w-full bg-white">
                <img
                  src={capturedPreview}
                  alt="Captured vehicle preview"
                  className="w-full max-h-[440px] object-contain bg-slate-50"
                />
                <div className="p-4 border-t border-slate-200 flex items-center justify-between gap-3">
                  <button
                    onClick={() => { setCapturedPreview(''); setCapturedBlob(null); startCamera(facingMode); }}
                    className="px-4 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs font-bold transition"
                  >
                    Retake Photo
                  </button>
                  <button
                    onClick={() => handleUploadFileOrCapture(null)}
                    disabled={uploading}
                    className="px-6 py-2.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 text-white text-xs font-extrabold shadow-md shadow-emerald-500/20 transition flex items-center gap-2"
                  >
                    <Sparkles className="w-4 h-4" />
                    {uploading ? 'Scanning with AI CV...' : 'Save & Run AI Damage Scan'}
                  </button>
                </div>
              </div>
            ) : activeImage ? (
              <img
                src={activeImage.url}
                alt={`${selectedAngle} ${selectedPhase}`}
                className="w-full h-auto max-h-[500px] object-contain rounded-xl"
              />
            ) : (
              <div className="text-center p-8 space-y-4 text-slate-500 max-w-md">
                <div className="w-14 h-14 rounded-2xl bg-sky-50 border border-sky-200 flex items-center justify-center mx-auto text-sky-600">
                  <Camera className="w-7 h-7" />
                </div>
                <div className="space-y-1">
                  <p className="text-sm font-bold text-slate-800">
                    No photograph uploaded yet for {selectedAngle} view
                  </p>
                  <p className="text-xs text-slate-500">
                    Capture a live photo using your device camera or upload an image to run automated YOLOv8 damage detection.
                  </p>
                </div>
                <div className="flex items-center justify-center gap-3 pt-1">
                  <button
                    onClick={requestCameraPermission}
                    className="px-4 py-2 rounded-xl bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold shadow-sm transition flex items-center gap-1.5"
                  >
                    <Video className="w-3.5 h-3.5" />
                    Allow Camera &amp; Capture
                  </button>
                  <button
                    onClick={() => fileInputRef.current?.click()}
                    className="px-4 py-2 rounded-xl bg-white border border-slate-200 hover:border-slate-300 text-slate-700 text-xs font-semibold transition flex items-center gap-1.5"
                  >
                    <Upload className="w-3.5 h-3.5" />
                    Choose File
                  </button>
                </div>
              </div>
            )}

            {!cameraActive && !capturedPreview && (
              <div className="absolute bottom-3 left-3 px-2.5 py-1 rounded-lg bg-white/90 backdrop-blur border border-slate-200 text-[10px] font-mono text-sky-700 font-semibold shadow-sm">
                AI CV Engine &bull; YOLOv8 Architecture
              </div>
            )}
          </div>
        </div>

        {/* Right Col: Detected Damage Breakdown */}
        <div className="space-y-4">
          <div className="p-6 rounded-2xl glass-panel space-y-4">
            <h3 className="text-base font-bold text-slate-900 flex items-center justify-between">
              <span>Detected Damage Items</span>
              <span className="text-xs font-mono px-2.5 py-0.5 rounded-full bg-sky-50 border border-sky-200 text-sky-700 font-bold">
                {activeDamages.length} Found
              </span>
            </h3>

            {activeDamages.length === 0 ? (
              <div className="p-6 rounded-xl bg-emerald-50/70 border border-emerald-200 text-center space-y-2">
                <CheckCircle2 className="w-8 h-8 text-emerald-600 mx-auto" />
                <p className="text-xs font-bold text-slate-900">Clean Body Panel</p>
                <p className="text-[11px] text-slate-600">
                  Zero scratches or structural deformities registered on this perspective.
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {activeDamages.map((dmg) => (
                  <div
                    key={dmg.id}
                    className={`p-3.5 rounded-xl border text-xs space-y-1.5 ${
                      dmg.is_new_damage
                        ? 'bg-rose-50 border-rose-200 text-rose-900'
                        : 'bg-slate-50 border-slate-200 text-slate-800'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="font-bold text-slate-900 uppercase tracking-wider font-mono">
                        {dmg.damage_type}
                      </span>
                      <span className={`px-2 py-0.5 rounded text-[10px] font-semibold uppercase ${
                        dmg.severity === 'severe' ? 'bg-rose-100 text-rose-700' : 'bg-amber-100 text-amber-700'
                      }`}>
                        {dmg.severity}
                      </span>
                    </div>

                    <p className="text-slate-600 text-[11px]">{dmg.summary}</p>

                    <div className="flex items-center justify-between text-[10px] text-slate-500 pt-1 border-t border-slate-200 font-mono">
                      <span>Confidence: {Math.round(dmg.confidence_score * 100)}%</span>
                      <span>Phase: {dmg.phase}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* AI Inspection Certificate Card */}
          <div className="p-5 rounded-2xl glass-panel text-xs space-y-3">
            <div className="flex items-center gap-2 text-sky-700 font-bold">
              <Shield className="w-4 h-4" />
              <span>Inspection Transparency Guarantee</span>
            </div>
            <p className="text-slate-600 leading-relaxed text-[11px]">
              Every photograph is timestamped and cryptographically linked to Ticket <strong className="text-slate-900">{ticket?.ticket_uuid}</strong>.
              Computer vision prevents false claims and ensures complete mutual accountability.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};

export default InspectionReport;
