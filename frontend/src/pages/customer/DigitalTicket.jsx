import React, { useState, useEffect } from 'react';
import { useParams, Link } from 'react-router-dom';
import { QRCodeSVG } from 'qrcode.react';
import { ticketService, retrievalService } from '../../services/api';
import {
  Shield, Clock, Navigation, Eye, CheckCircle2, AlertCircle,
  Sparkles, CreditCard, Smartphone, Wallet, Copy, Check,
  Maximize2, X, Printer, RefreshCw, Lock, Receipt
} from 'lucide-react';

const STATUS_STEPS = [
  { key: 'requested', label: 'Requested' },
  { key: 'checked_in', label: 'Checked In' },
  { key: 'parked', label: 'Parked' },
  { key: 'in_retrieval', label: 'Retrieving' },
  { key: 'completed', label: 'Returned' }
];

const DigitalTicket = () => {
  const { ticketUuid } = useParams();
  const [ticket, setTicket] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retrievalStatus, setRetrievalStatus] = useState('');
  const [requesting, setRequesting] = useState(false);

  // Interactive UI states
  const [copiedField, setCopiedField] = useState('');
  const [qrZoomed, setQrZoomed] = useState(false);
  const [paymentMethod, setPaymentMethod] = useState('card');
  const [upiId, setUpiId] = useState('customer@okaxis');
  const [cardLast4, setCardLast4] = useState('4242');
  const [paying, setPaying] = useState(false);
  const [paymentSuccessMsg, setPaymentSuccessMsg] = useState('');

  const fetchTicket = async () => {
    try {
      const res = await ticketService.getById(ticketUuid);
      setTicket(res.data);
    } catch (err) {
      setError(err.response?.data?.detail || 'Ticket not found or unauthorized.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchTicket();
  }, [ticketUuid]);

  const handleCopy = (label, value) => {
    navigator.clipboard?.writeText(value);
    setCopiedField(label);
    setTimeout(() => setCopiedField(''), 1800);
  };

  const handleRequestRetrieval = async () => {
    if (!ticket) return;
    setRequesting(true);
    try {
      const res = await retrievalService.request({
        ticket_id: ticket.id,
        customer_notes: 'Retrieval requested via digital ticket QR interface'
      });
      setRetrievalStatus(`Retrieval Queued! AI Estimated Arrival: ${res.data.estimated_retrieval_mins} min (${res.data.priority_level} Priority).`);
      fetchTicket();
    } catch (err) {
      alert(err.response?.data?.detail || 'Failed to request retrieval');
    } finally {
      setRequesting(false);
    }
  };

  const handlePayNow = async () => {
    if (!ticket || ticket.payment_status === 'paid') return;
    setPaying(true);
    setPaymentSuccessMsg('');
    try {
      const res = await ticketService.pay(ticket.id, paymentMethod);
      setTicket(res.data);
      setPaymentSuccessMsg(`Payment of $${(res.data.fee || 25).toFixed(2)} confirmed via ${paymentMethod.toUpperCase()}! Digital receipt generated.`);
    } catch (err) {
      alert(err.response?.data?.detail || 'Payment failed. Please try again.');
    } finally {
      setPaying(false);
    }
  };

  if (loading) {
    return <div className="text-center py-20 text-slate-500 font-mono text-sm">Loading Cryptographic Ticket...</div>;
  }

  if (error || !ticket) {
    return (
      <div className="max-w-md mx-auto text-center py-20 space-y-4">
        <AlertCircle className="w-12 h-12 text-rose-500 mx-auto" />
        <h2 className="text-xl font-bold text-slate-900">Ticket Verification Error</h2>
        <p className="text-xs text-slate-500">{error || 'Ticket could not be verified.'}</p>
        <Link to="/customer/dashboard" className="inline-block px-4 py-2 rounded-xl bg-sky-600 text-xs font-semibold text-white">
          Return to Dashboard
        </Link>
      </div>
    );
  }

  const getStatusBadge = (status) => {
    switch (status) {
      case 'requested':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-amber-50 text-amber-700 border border-amber-200">Valet Requested</span>;
      case 'checked_in':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-sky-50 text-sky-700 border border-sky-200">Checked In</span>;
      case 'parked':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200">Parked &amp; Guarded</span>;
      case 'retrieval_requested':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-purple-50 text-purple-700 border border-purple-200">Retrieval In Queue</span>;
      case 'in_retrieval':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-sky-100 text-sky-800 border border-sky-300 animate-pulse">Attendant In Transit</span>;
      case 'ready_for_pickup':
        return <span className="px-3 py-1 rounded-full text-xs font-bold bg-emerald-600 text-white animate-bounce">Ready At Exit Portico!</span>;
      case 'completed':
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">Completed &amp; Returned</span>;
      default:
        return <span className="px-3 py-1 rounded-full text-xs font-semibold bg-slate-100 text-slate-600">{status}</span>;
    }
  };

  const getStepIndex = () => {
    if (ticket.status === 'requested') return 0;
    if (ticket.status === 'checked_in') return 1;
    if (ticket.status === 'parked') return 2;
    if (['retrieval_requested', 'in_retrieval', 'ready_for_pickup'].includes(ticket.status)) return 3;
    return 4;
  };

  const activeStep = getStepIndex();
  const qrUrl = `${window.location.origin}/ticket/${ticket.ticket_uuid}?pin=${ticket.pin_code}`;
  const totalFee = ticket.fee || 25.0;
  const baseServiceFee = +(totalFee * 0.72).toFixed(2);
  const aiGuardFee = +(totalFee * 0.20).toFixed(2);
  const taxFee = +(totalFee - baseServiceFee - aiGuardFee).toFixed(2);
  const isPaid = ticket.payment_status === 'paid';

  return (
    <div className="max-w-5xl mx-auto space-y-6">
      {/* Fullscreen QR Zoom Modal */}
      {qrZoomed && (
        <div className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-4" onClick={() => setQrZoomed(false)}>
          <div className="bg-white rounded-3xl p-8 max-w-sm w-full text-center space-y-4 shadow-2xl border border-slate-200" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between">
              <span className="text-xs font-mono uppercase text-sky-700 font-bold">High-Contrast Scanner QR</span>
              <button onClick={() => setQrZoomed(false)} className="p-1.5 rounded-lg hover:bg-slate-100 text-slate-500">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 bg-white rounded-2xl border-2 border-slate-200 inline-block">
              <QRCodeSVG value={qrUrl} size={240} level="H" includeMargin={false} />
            </div>
            <p className="font-mono text-2xl font-extrabold text-slate-900 tracking-widest">{ticket.pin_code || '1234'}</p>
            <p className="text-xs text-slate-500">{ticket.ticket_uuid}</p>
          </div>
        </div>
      )}

      {/* Top Banner */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <span className="text-xs font-mono uppercase tracking-widest text-sky-600 font-bold">Official Digital Valet Ticket</span>
          <h1 className="text-2xl sm:text-3xl font-extrabold text-slate-900">Contactless Valet Pass &amp; Checkout</h1>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={fetchTicket}
            className="px-3.5 py-2 rounded-xl bg-white border border-slate-200 hover:border-sky-300 text-slate-700 text-xs font-semibold flex items-center gap-1.5 shadow-sm transition"
          >
            <RefreshCw className="w-3.5 h-3.5 text-sky-600" />
            Refresh Status
          </button>
          <button
            onClick={() => window.print()}
            className="px-3.5 py-2 rounded-xl bg-white border border-slate-200 hover:border-sky-300 text-slate-700 text-xs font-semibold flex items-center gap-1.5 shadow-sm transition"
          >
            <Printer className="w-3.5 h-3.5 text-slate-600" />
            Print Pass
          </button>
        </div>
      </div>

      {/* Interactive Live Lifecycle Stepper */}
      <div className="p-5 rounded-2xl glass-panel">
        <div className="flex items-center justify-between gap-2 overflow-x-auto">
          {STATUS_STEPS.map((step, idx) => {
            const done = idx <= activeStep;
            const current = idx === activeStep;
            return (
              <div key={step.key} className="flex-1 min-w-[90px] flex flex-col items-center text-center relative">
                <div className={`w-8 h-8 rounded-full flex items-center justify-center text-xs font-bold border transition ${
                  current
                    ? 'bg-sky-600 text-white border-sky-600 ring-4 ring-sky-100'
                    : done
                    ? 'bg-emerald-500 text-white border-emerald-500'
                    : 'bg-slate-100 text-slate-400 border-slate-200'
                }`}>
                  {done && !current ? <Check className="w-4 h-4" /> : idx + 1}
                </div>
                <span className={`text-[11px] mt-1.5 font-semibold ${done ? 'text-slate-900' : 'text-slate-400'}`}>
                  {step.label}
                </span>
              </div>
            );
          })}
        </div>
      </div>

      {retrievalStatus && (
        <div className="p-4 rounded-xl bg-purple-50 border border-purple-200 text-purple-800 text-xs flex items-center gap-2 font-medium">
          <Sparkles className="w-4 h-4 flex-shrink-0 text-purple-600" />
          <span>{retrievalStatus}</span>
        </div>
      )}

      {paymentSuccessMsg && (
        <div className="p-4 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs flex items-center gap-2 font-semibold">
          <CheckCircle2 className="w-4 h-4 flex-shrink-0 text-emerald-600" />
          <span>{paymentSuccessMsg}</span>
        </div>
      )}

      {/* Two-column Interactive Pass + Professional Payment Portal */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        {/* Left 7 Cols: Digital QR Valet Pass */}
        <div className="lg:col-span-7 rounded-3xl glass-panel-glow overflow-hidden">
          {/* Ticket Header */}
          <div className="p-6 bg-gradient-to-r from-sky-50 via-white to-blue-50 border-b border-slate-200 flex items-center justify-between flex-wrap gap-3">
            <div className="flex items-center gap-3">
              <div className="w-11 h-11 rounded-xl bg-sky-600 text-white flex items-center justify-center shadow-md shadow-sky-500/20">
                <Shield className="w-5 h-5" />
              </div>
              <div>
                <p className="text-[10px] font-mono text-sky-700 uppercase font-bold">Verified Token</p>
                <div className="flex items-center gap-2">
                  <p className="font-mono font-extrabold text-slate-900 text-base">{ticket.ticket_uuid}</p>
                  <button
                    onClick={() => handleCopy('uuid', ticket.ticket_uuid)}
                    className="p-1 rounded hover:bg-sky-100 text-slate-500 hover:text-sky-700 transition"
                    title="Copy Ticket ID"
                  >
                    {copiedField === 'uuid' ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                  </button>
                </div>
              </div>
            </div>
            {getStatusBadge(ticket.status)}
          </div>

          {/* QR Code Presentation */}
          <div className="p-8 text-center bg-slate-50/70 border-b border-dashed border-slate-300 space-y-4">
            <div className="relative inline-block group">
              <div className="p-4 bg-white rounded-2xl inline-block shadow-lg border border-slate-200">
                <QRCodeSVG value={qrUrl} size={172} level="H" includeMargin={false} />
              </div>
              <button
                onClick={() => setQrZoomed(true)}
                className="mt-2 mx-auto flex items-center gap-1.5 px-3 py-1 rounded-full bg-white border border-slate-200 hover:border-sky-300 text-[11px] font-semibold text-slate-600 hover:text-sky-700 shadow-sm transition"
              >
                <Maximize2 className="w-3 h-3" />
                Enlarge QR for Scanner
              </button>
            </div>

            <div>
              <p className="text-xs text-slate-500 uppercase font-mono font-semibold">Checkout Verification PIN</p>
              <div className="inline-flex items-center gap-2 mt-1">
                <p className="text-3xl font-extrabold font-mono text-sky-600 tracking-widest">
                  {ticket.pin_code || '1234'}
                </p>
                <button
                  onClick={() => handleCopy('pin', ticket.pin_code || '1234')}
                  className="p-1.5 rounded-lg bg-white border border-slate-200 hover:border-sky-300 text-slate-500 hover:text-sky-700 transition"
                  title="Copy PIN"
                >
                  {copiedField === 'pin' ? <Check className="w-3.5 h-3.5 text-emerald-600" /> : <Copy className="w-3.5 h-3.5" />}
                </button>
              </div>
              <p className="text-[11px] text-slate-500 mt-1">Present this QR code or PIN to the valet attendant at vehicle retrieval</p>
            </div>
          </div>

          {/* Vehicle & Customer Details */}
          <div className="p-6 space-y-4 bg-white text-xs">
            <div className="grid grid-cols-2 gap-4">
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block uppercase font-mono text-[10px]">Vehicle</span>
                <span className="font-bold text-slate-900 text-sm">{ticket.vehicle?.make} {ticket.vehicle?.model}</span>
                <span className="font-mono text-sky-700 block font-semibold">{ticket.vehicle?.license_plate} &bull; {ticket.vehicle?.color}</span>
              </div>
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block uppercase font-mono text-[10px]">Assigned Slot</span>
                <span className="font-bold text-emerald-700 text-sm">{ticket.parking_slot?.slot_number || 'VIP Bay 01'}</span>
                <span className="text-slate-500 block">{ticket.parking_slot?.floor_level || 'Ground Floor'} (Zone {ticket.parking_slot?.section || 'A'})</span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-4">
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block uppercase font-mono text-[10px]">Customer</span>
                <span className="font-semibold text-slate-800">{ticket.customer?.full_name}</span>
                <span className="text-slate-500 block">{ticket.customer?.phone || 'Verified Member'}</span>
              </div>
              <div className="p-3 rounded-xl bg-slate-50 border border-slate-100">
                <span className="text-slate-400 block uppercase font-mono text-[10px]">Check-In Timestamp</span>
                <span className="font-semibold text-slate-800">
                  {ticket.check_in_time ? new Date(ticket.check_in_time).toLocaleTimeString() : 'Handover Pending'}
                </span>
                <span className="text-slate-500 block">AI ETA: {ticket.estimated_wait_time_mins || 6.0} mins</span>
              </div>
            </div>
          </div>

          {/* Linked Nav Buttons */}
          <div className="p-4 bg-slate-50 border-t border-slate-200 flex items-center justify-between gap-3 text-xs">
            <Link
              to={`/customer/inspection/${ticket.id}`}
              className="flex-1 py-2.5 rounded-xl bg-white border border-slate-200 hover:border-sky-400 text-center font-semibold text-slate-700 transition flex items-center justify-center gap-1.5 shadow-sm"
            >
              <Eye className="w-3.5 h-3.5 text-sky-600" />
              Damage Scan Report
            </Link>
            <Link
              to={`/customer/tracking/${ticket.id}`}
              className="flex-1 py-2.5 rounded-xl bg-white border border-slate-200 hover:border-blue-400 text-center font-semibold text-slate-700 transition flex items-center justify-center gap-1.5 shadow-sm"
            >
              <Navigation className="w-3.5 h-3.5 text-blue-600" />
              Live GPS Tracking
            </Link>
          </div>

          {/* Retrieval Trigger */}
          {['parked', 'checked_in'].includes(ticket.status) && (
            <div className="p-6 bg-gradient-to-t from-sky-50 to-white border-t border-slate-200 text-center space-y-3">
              <button
                onClick={handleRequestRetrieval}
                disabled={requesting}
                className="w-full py-3.5 rounded-xl bg-gradient-to-r from-indigo-600 via-blue-600 to-sky-500 text-white font-extrabold text-sm shadow-lg shadow-blue-500/20 hover:opacity-95 transition flex items-center justify-center gap-2"
              >
                <Clock className="w-4 h-4" />
                {requesting ? 'Calculating ML Arrival Time...' : 'Request Vehicle Retrieval Now'}
              </button>
              <p className="text-[11px] text-slate-500">
                Estimated Retrieval Time: <strong className="text-slate-900 font-mono">{ticket.estimated_wait_time_mins || 6.0} mins</strong> (AI Predictive Scheduling)
              </p>
            </div>
          )}
        </div>

        {/* Right 5 Cols: Professional Payment & Billing Portal */}
        <div className="lg:col-span-5 rounded-3xl glass-panel overflow-hidden">
          <div className="p-5 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="w-9 h-9 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-700">
                <Receipt className="w-4 h-4" />
              </div>
              <div>
                <h2 className="text-sm font-extrabold text-slate-900">Valet Billing &amp; Checkout</h2>
                <p className="text-[11px] text-slate-500">256-bit Encrypted Instant Settlement</p>
              </div>
            </div>
            <span className={`px-2.5 py-1 rounded-full text-[11px] font-bold uppercase ${
              isPaid
                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                : 'bg-amber-50 text-amber-700 border border-amber-200'
            }`}>
              {isPaid ? 'PAID' : 'DUE NOW'}
            </span>
          </div>

          <div className="p-6 space-y-5">
            {/* Itemized Fare Breakdown */}
            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200 space-y-2.5 text-xs">
              <div className="flex justify-between text-slate-600">
                <span>Standard / VIP Valet Parking</span>
                <span className="font-mono font-semibold text-slate-900">${baseServiceFee.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>AI 4-Angle Inspection &amp; Geofence Guard</span>
                <span className="font-mono font-semibold text-slate-900">${aiGuardFee.toFixed(2)}</span>
              </div>
              <div className="flex justify-between text-slate-600">
                <span>Facility &amp; Service Tax</span>
                <span className="font-mono font-semibold text-slate-900">${taxFee.toFixed(2)}</span>
              </div>
              <div className="pt-2.5 border-t border-slate-200 flex justify-between items-center">
                <span className="font-bold text-slate-900 text-sm">Total Amount</span>
                <span className="font-mono font-extrabold text-xl text-sky-700">${totalFee.toFixed(2)}</span>
              </div>
            </div>

            {isPaid ? (
              <div className="p-5 rounded-2xl bg-emerald-50/70 border border-emerald-200 text-center space-y-3">
                <CheckCircle2 className="w-10 h-10 text-emerald-600 mx-auto" />
                <div>
                  <p className="text-sm font-extrabold text-emerald-900">Payment Verified &amp; Settled</p>
                  <p className="text-xs text-emerald-700 mt-0.5">
                    Receipt Ref: <span className="font-mono font-semibold">RCPT-{ticket.ticket_uuid?.slice(-6)}</span>
                  </p>
                </div>
                <button
                  onClick={() => window.print()}
                  className="w-full py-2.5 rounded-xl bg-white border border-emerald-300 hover:bg-emerald-50 text-emerald-800 text-xs font-bold transition flex items-center justify-center gap-1.5"
                >
                  <Printer className="w-3.5 h-3.5" />
                  Download / Print Tax Receipt
                </button>
              </div>
            ) : (
              <div className="space-y-4">
                <div>
                  <label className="text-[11px] font-mono uppercase text-slate-500 font-bold block mb-2">
                    Select Payment Method
                  </label>
                  <div className="grid grid-cols-3 gap-2">
                    {[
                      { id: 'card', label: 'Card', icon: CreditCard },
                      { id: 'upi', label: 'UPI / QR', icon: Smartphone },
                      { id: 'wallet', label: 'Express', icon: Wallet }
                    ].map((method) => {
                      const Icon = method.icon;
                      const active = paymentMethod === method.id;
                      return (
                        <button
                          key={method.id}
                          onClick={() => setPaymentMethod(method.id)}
                          className={`p-3 rounded-xl border text-xs font-bold flex flex-col items-center gap-1.5 transition ${
                            active
                              ? 'bg-sky-50 border-sky-500 text-sky-700 shadow-sm'
                              : 'bg-white border-slate-200 text-slate-600 hover:border-slate-300'
                          }`}
                        >
                          <Icon className="w-4 h-4" />
                          <span>{method.label}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>

                {/* Method-specific interactive input */}
                {paymentMethod === 'card' && (
                  <div className="p-4 rounded-2xl bg-gradient-to-br from-slate-800 to-slate-900 text-white space-y-3 shadow-md">
                    <div className="flex items-center justify-between text-[11px] text-slate-300 font-mono">
                      <span>VISA / MASTERCARD</span>
                      <span>CONTACTLESS</span>
                    </div>
                    <p className="font-mono text-base tracking-widest">•••• •••• •••• {cardLast4}</p>
                    <div className="flex items-center justify-between text-[11px]">
                      <span className="text-slate-300">{ticket.customer?.full_name || 'VALET MEMBER'}</span>
                      <input
                        type="text"
                        maxLength={4}
                        value={cardLast4}
                        onChange={(e) => setCardLast4(e.target.value.replace(/\D/g, '').slice(0, 4))}
                        className="w-16 px-2 py-0.5 rounded bg-white/10 border border-white/20 text-right font-mono text-white text-xs focus:outline-none"
                        title="Last 4 digits"
                      />
                    </div>
                  </div>
                )}

                {paymentMethod === 'upi' && (
                  <div className="space-y-2">
                    <label className="text-xs font-semibold text-slate-700 block">Enter UPI ID</label>
                    <input
                      type="text"
                      value={upiId}
                      onChange={(e) => setUpiId(e.target.value)}
                      placeholder="yourname@upi"
                      className="w-full px-3.5 py-2.5 rounded-xl bg-white border border-slate-200 text-xs text-slate-900 focus:outline-none focus:border-sky-500"
                    />
                  </div>
                )}

                {paymentMethod === 'wallet' && (
                  <div className="p-3.5 rounded-xl bg-sky-50 border border-sky-200 text-xs text-sky-800">
                    One-tap settlement using your linked <strong>Apple Pay / Google Pay / Valet Wallet</strong>.
                  </div>
                )}

                <button
                  onClick={handlePayNow}
                  disabled={paying}
                  className="w-full py-3.5 rounded-xl bg-gradient-to-r from-emerald-500 to-teal-600 hover:opacity-95 text-white font-extrabold text-sm shadow-lg shadow-emerald-500/20 transition flex items-center justify-center gap-2"
                >
                  <Lock className="w-4 h-4" />
                  {paying ? 'Processing Secure Payment...' : `Pay $${totalFee.toFixed(2)} Securely`}
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

export default DigitalTicket;
