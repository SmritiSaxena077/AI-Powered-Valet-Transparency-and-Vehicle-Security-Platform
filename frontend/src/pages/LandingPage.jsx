import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import {
  Shield, Eye, Navigation, Clock, CheckCircle, ArrowRight,
  Car, Sparkles, Quote, ChevronLeft, ChevronRight, Lock
} from 'lucide-react';

const SAFETY_QUOTES = [
  {
    tag: 'Peace of Mind',
    quote: 'Leave the keys, keep the peace of mind — AI watches every meter and every moment.',
    sub: '24/7 Computer Vision & Geofence Protection'
  },
  {
    tag: 'Away From Worry',
    quote: 'Be miles away from rescue, never away from your vehicle’s live security.',
    sub: 'Instant Joyride & Perimeter Breach Alerts'
  },
  {
    tag: 'Zero Blind Spots',
    quote: 'Every scratch checked. Every turn tracked. Every second accounted for.',
    sub: '4-Angle YOLOv8 & OpenCV Condition Verification'
  },
  {
    tag: 'Smart Retrieval',
    quote: 'Your car arrives right as you step out — zero waiting, 100% precision.',
    sub: 'Random Forest Predictive Dispatch Scheduling'
  }
];

const LandingPage = () => {
  const { user, quickLogin } = useAuth();
  const [quoteIdx, setQuoteIdx] = useState(0);
  const [autoPlay, setAutoPlay] = useState(true);

  useEffect(() => {
    if (!autoPlay) return;
    const timer = setInterval(() => {
      setQuoteIdx((prev) => (prev + 1) % SAFETY_QUOTES.length);
    }, 5000);
    return () => clearInterval(timer);
  }, [autoPlay]);

  const activeQuote = SAFETY_QUOTES[quoteIdx];

  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900 flex flex-col font-sans">
      {/* Top Navigation */}
      <header className="h-20 border-b border-slate-200/90 px-6 lg:px-12 flex items-center justify-between sticky top-0 bg-white/90 backdrop-blur-md z-50 shadow-sm">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-sky-500 to-blue-600 flex items-center justify-center shadow-md shadow-sky-500/20">
            <Shield className="w-5 h-5 text-white" />
          </div>
          <div>
            <span className="font-extrabold text-xl tracking-tight text-slate-900">
              VALET<span className="text-sky-600">AI</span>
            </span>
            <span className="block text-[10px] tracking-widest text-slate-500 font-mono -mt-1 uppercase">
              Next-Gen Valet Security
            </span>
          </div>
        </div>

        <nav className="hidden md:flex items-center gap-8 text-sm font-semibold text-slate-600">
          <Link to="/about" className="hover:text-sky-600 transition">About Solution</Link>
          <Link to="/features" className="hover:text-sky-600 transition">AI Modules</Link>
          <a href="#fleet-showcase" className="hover:text-sky-600 transition">Smart Fleet</a>
          <a href="#demo-access" className="hover:text-sky-600 transition">Demo Access</a>
        </nav>

        <div className="flex items-center gap-3">
          {user ? (
            <Link
              to={user.role === 'admin' ? '/admin/dashboard' : (user.role === 'valet_staff' ? '/staff/dashboard' : '/customer/dashboard')}
              className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 text-white font-bold text-sm shadow-md shadow-sky-500/20 hover:opacity-95 transition flex items-center gap-2"
            >
              Open Dashboard
              <ArrowRight className="w-4 h-4" />
            </Link>
          ) : (
            <>
              <Link
                to="/login"
                className="px-4 py-2 rounded-xl text-sm font-semibold text-slate-700 hover:text-slate-900 hover:bg-slate-100 transition"
              >
                Sign In
              </Link>
              <Link
                to="/register"
                className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 text-white font-bold text-sm shadow-md shadow-sky-500/20 hover:opacity-95 transition"
              >
                Get Started
              </Link>
            </>
          )}
        </div>
      </header>

      {/* Hero Section with Vehicle Photo & Interactive Tagline */}
      <section className="relative px-6 lg:px-12 pt-12 pb-20 overflow-hidden bg-gradient-to-b from-white via-sky-50/40 to-[#F8FAFC]">
        <div className="max-w-7xl mx-auto grid grid-cols-1 lg:grid-cols-12 gap-10 items-center">
          {/* Left Hero Content */}
          <div className="lg:col-span-6 space-y-6">
            <div className="inline-flex items-center gap-2 px-4 py-1.5 rounded-full bg-sky-50 border border-sky-200 text-sky-700 text-xs font-bold tracking-wide uppercase">
              <Sparkles className="w-3.5 h-3.5 text-sky-600" />
              AI-Powered Valet Transparency &amp; Security
            </div>

            <h1 className="text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight leading-[1.1] text-slate-900">
              Valet Parking Made{' '}
              <span className="bg-gradient-to-r from-sky-600 via-blue-600 to-indigo-600 bg-clip-text text-transparent">
                Transparent, Smart &amp; Secure
              </span>
            </h1>

            <p className="text-base sm:text-lg text-slate-600 leading-relaxed">
              Eliminate vehicle anxiety with live camera damage verification, real-time GPS geofence
              joyride prevention, and predictive machine learning vehicle retrieval.
            </p>

            {/* Interactive Rotating Safety Quotation Card */}
            <div
              onMouseEnter={() => setAutoPlay(false)}
              onMouseLeave={() => setAutoPlay(true)}
              className="p-5 rounded-2xl bg-white border border-sky-200/90 shadow-lg shadow-sky-500/10 space-y-3 transition-all"
            >
              <div className="flex items-center justify-between">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-sky-50 text-sky-700 text-[11px] font-bold uppercase tracking-wider">
                  <Quote className="w-3 h-3" />
                  {activeQuote.tag}
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => setQuoteIdx((prev) => (prev - 1 + SAFETY_QUOTES.length) % SAFETY_QUOTES.length)}
                    className="p-1 rounded-lg hover:bg-slate-100 text-slate-500 hover:text-slate-900 transition"
                    aria-label="Previous tagline"
                  >
                    <ChevronLeft className="w-4 h-4" />
                  </button>
                  <button
                    onClick={() => setQuoteIdx((prev) => (prev + 1) % SAFETY_QUOTES.length)}
                    className="p-1 rounded-lg hover:bg-slate-100 text-slate-500 hover:text-slate-900 transition"
                    aria-label="Next tagline"
                  >
                    <ChevronRight className="w-4 h-4" />
                  </button>
                </div>
              </div>

              <p className="text-base font-bold text-slate-900 italic leading-snug">
                &ldquo;{activeQuote.quote}&rdquo;
              </p>

              <div className="flex items-center justify-between pt-1">
                <span className="text-[11px] font-mono text-slate-500">{activeQuote.sub}</span>
                <div className="flex items-center gap-1.5">
                  {SAFETY_QUOTES.map((q, idx) => (
                    <button
                      key={q.tag}
                      onClick={() => setQuoteIdx(idx)}
                      className={`h-1.5 rounded-full transition-all ${
                        idx === quoteIdx ? 'w-6 bg-sky-600' : 'w-2 bg-slate-200 hover:bg-slate-300'
                      }`}
                      aria-label={`Select quote ${idx + 1}`}
                    />
                  ))}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-4 pt-2">
              <Link
                to="/register"
                className="px-7 py-3.5 rounded-xl bg-gradient-to-r from-sky-500 to-blue-600 text-white font-extrabold text-sm shadow-lg shadow-sky-500/25 hover:scale-[1.02] transition"
              >
                Start Free Valet Session
              </Link>
              <a
                href="#demo-access"
                className="px-6 py-3.5 rounded-xl bg-white border border-slate-200 hover:border-sky-300 text-slate-800 font-semibold text-sm shadow-sm transition flex items-center gap-2"
              >
                One-Click Role Demo
                <ArrowRight className="w-4 h-4 text-sky-600" />
              </a>
            </div>
          </div>

          {/* Right Hero Vehicle Photography Showcase */}
          <div className="lg:col-span-6 relative">
            <div className="rounded-3xl overflow-hidden border border-slate-200 shadow-2xl bg-white p-2">
              <img
                src="/images/hero-valet-car.jpg"
                alt="Luxury sedan at bright modern ValetAI portico"
                className="w-full h-[380px] sm:h-[430px] object-cover rounded-2xl"
              />
            </div>

            {/* Floating Live Telemetry Pill */}
            <div className="absolute -bottom-5 left-6 right-6 sm:left-8 sm:right-auto sm:w-80 p-4 rounded-2xl bg-white/95 backdrop-blur border border-slate-200 shadow-xl flex items-center gap-3.5">
              <div className="w-10 h-10 rounded-xl bg-emerald-50 border border-emerald-200 flex items-center justify-center text-emerald-600 flex-shrink-0">
                <Lock className="w-5 h-5" />
              </div>
              <div>
                <p className="text-xs font-extrabold text-slate-900">AI Sentry &amp; Geofence Armed</p>
                <p className="text-[11px] text-slate-500">Live 4-angle inspection &bull; 400m safe zone</p>
              </div>
            </div>
          </div>
        </div>

        {/* Quick Metrics Strip */}
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 pt-16 max-w-5xl mx-auto">
          <div className="p-4 rounded-2xl glass-panel text-center">
            <p className="text-2xl font-extrabold text-sky-600 font-mono">100%</p>
            <p className="text-xs text-slate-500 mt-1 font-medium">Multi-Angle Inspection</p>
          </div>
          <div className="p-4 rounded-2xl glass-panel text-center">
            <p className="text-2xl font-extrabold text-emerald-600 font-mono">&lt; 15s</p>
            <p className="text-xs text-slate-500 mt-1 font-medium">Geofence Alert Latency</p>
          </div>
          <div className="p-4 rounded-2xl glass-panel text-center">
            <p className="text-2xl font-extrabold text-blue-600 font-mono">0.888</p>
            <p className="text-xs text-slate-500 mt-1 font-medium">Retrieval R² Accuracy</p>
          </div>
          <div className="p-4 rounded-2xl glass-panel text-center">
            <p className="text-2xl font-extrabold text-indigo-600 font-mono">QR + Pay</p>
            <p className="text-xs text-slate-500 mt-1 font-medium">Contactless Digital Pass</p>
          </div>
        </div>
      </section>

      {/* Vehicle Visual Showcase Section */}
      <section id="fleet-showcase" className="py-16 px-6 lg:px-12 bg-white border-y border-slate-200/80">
        <div className="max-w-6xl mx-auto space-y-10">
          <div className="text-center space-y-2">
            <span className="text-xs font-mono uppercase tracking-widest text-sky-600 font-bold">Visual Transparency</span>
            <h2 className="text-3xl font-extrabold text-slate-900">See Every Stage of Your Vehicle&apos;s Journey</h2>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-8">
            <div className="rounded-3xl overflow-hidden border border-slate-200 bg-slate-50 shadow-sm hover:shadow-lg transition group">
              <div className="overflow-hidden h-64">
                <img
                  src="/images/ai-scan-car.jpg"
                  alt="AI Computer Vision Vehicle Inspection Bay"
                  className="w-full h-full object-cover group-hover:scale-105 transition duration-500"
                />
              </div>
              <div className="p-6 space-y-2">
                <span className="text-[11px] font-mono font-bold text-sky-700 uppercase">Step 1 &bull; Live Camera &amp; AI Scan</span>
                <h3 className="text-xl font-bold text-slate-900">Instant Condition Verification</h3>
                <p className="text-sm text-slate-600">
                  Capture front, rear, and side angles directly from your browser camera or valet tablet with real-time YOLOv8 &amp; OpenCV damage mapping.
                </p>
              </div>
            </div>

            <div className="rounded-3xl overflow-hidden border border-slate-200 bg-slate-50 shadow-sm hover:shadow-lg transition group">
              <div className="overflow-hidden h-64">
                <img
                  src="/images/smart-garage.jpg"
                  alt="Smart Valet Indoor Parking Facility"
                  className="w-full h-full object-cover group-hover:scale-105 transition duration-500"
                />
              </div>
              <div className="p-6 space-y-2">
                <span className="text-[11px] font-mono font-bold text-emerald-700 uppercase">Step 2 &bull; Guarded Bays &amp; Fast Retrieval</span>
                <h3 className="text-xl font-bold text-slate-900">Monitored Smart Bays</h3>
                <p className="text-sm text-slate-600">
                  Assigned slots are continuously protected by GPS geofencing, speed anomaly detection, and ML-scheduled retrieval dispatch.
                </p>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* The 3 Core AI Pillars */}
      <section className="py-20 px-6 lg:px-12 bg-[#F4F7FB]">
        <div className="max-w-6xl mx-auto space-y-12">
          <div className="text-center space-y-3">
            <h2 className="text-xs font-mono uppercase tracking-widest text-sky-600 font-bold">Core AI Engines</h2>
            <p className="text-3xl font-extrabold text-slate-900">Three Intelligent Modules Built for Total Vehicle Security</p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-8">
            <div className="p-7 rounded-2xl glass-panel hover:border-sky-300 transition group space-y-4">
              <div className="w-12 h-12 rounded-xl bg-sky-50 border border-sky-200 flex items-center justify-center text-sky-600 group-hover:scale-110 transition">
                <Eye className="w-6 h-6" />
              </div>
              <h3 className="text-xl font-bold text-slate-900">Automated Condition Assessment</h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                4-angle computer vision inspection using YOLOv8 &amp; OpenCV. Compares check-in vs checkout images via homography alignment and SSIM masks.
              </p>
              <ul className="text-xs text-slate-700 space-y-2 pt-2">
                <li className="flex items-center gap-2"><CheckCircle className="w-3.5 h-3.5 text-sky-600" /> Browser camera capture &amp; AI scan</li>
                <li className="flex items-center gap-2"><CheckCircle className="w-3.5 h-3.5 text-sky-600" /> Side-by-side differential inspection</li>
              </ul>
            </div>

            <div className="p-7 rounded-2xl glass-panel hover:border-blue-300 transition group space-y-4">
              <div className="w-12 h-12 rounded-xl bg-blue-50 border border-blue-200 flex items-center justify-center text-blue-600 group-hover:scale-110 transition">
                <Navigation className="w-6 h-6" />
              </div>
              <h3 className="text-xl font-bold text-slate-900">Geospatial Joyride Radar</h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                Real-time Haversine geofence monitoring around the valet hub. Detects perimeter breaches, speed violations (&gt;35 km/h), and rapid acceleration.
              </p>
              <ul className="text-xs text-slate-700 space-y-2 pt-2">
                <li className="flex items-center gap-2"><CheckCircle className="w-3.5 h-3.5 text-blue-600" /> 400m perimeter &amp; polygon ray-casting</li>
                <li className="flex items-center gap-2"><CheckCircle className="w-3.5 h-3.5 text-blue-600" /> Live Leaflet map telemetry</li>
              </ul>
            </div>

            <div className="p-7 rounded-2xl glass-panel hover:border-indigo-300 transition group space-y-4">
              <div className="w-12 h-12 rounded-xl bg-indigo-50 border border-indigo-200 flex items-center justify-center text-indigo-600 group-hover:scale-110 transition">
                <Clock className="w-6 h-6" />
              </div>
              <h3 className="text-xl font-bold text-slate-900">Predictive Vehicle Retrieval</h3>
              <p className="text-sm text-slate-600 leading-relaxed">
                RandomForestRegressor trained on 2,500+ historical valet logs estimates delivery wait time and prioritizes valet dispatch automatically.
              </p>
              <ul className="text-xs text-slate-700 space-y-2 pt-2">
                <li className="flex items-center gap-2"><CheckCircle className="w-3.5 h-3.5 text-indigo-600" /> 42.8% MAE improvement over baseline</li>
                <li className="flex items-center gap-2"><CheckCircle className="w-3.5 h-3.5 text-indigo-600" /> Instant digital pass &amp; checkout pay</li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* Evaluator Quick-Demo Role Access Section */}
      <section id="demo-access" className="py-20 px-6 lg:px-12 bg-white border-t border-slate-200">
        <div className="max-w-4xl mx-auto text-center space-y-8">
          <div className="space-y-3">
            <h2 className="text-xs font-mono uppercase tracking-widest text-sky-600 font-bold">Immediate Project Evaluation</h2>
            <p className="text-3xl font-extrabold text-slate-900">Explore All Three Roles with One-Click Access</p>
            <p className="text-slate-600 text-sm max-w-xl mx-auto">
              Click any role below to launch the respective portal populated with real database records.
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-3 gap-6 pt-4">
            <button
              onClick={() => quickLogin('customer')}
              className="p-6 rounded-2xl bg-emerald-50/40 border border-emerald-200 hover:border-emerald-400 hover:bg-emerald-50 transition text-left group shadow-sm"
            >
              <div className="w-10 h-10 rounded-xl bg-emerald-100 text-emerald-700 flex items-center justify-center mb-4 group-hover:scale-110 transition">
                <Car className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-slate-900 mb-1">Customer Portal</h3>
              <p className="text-xs text-slate-600">Digital QR ticket, online payment, live GPS tracking, and camera damage inspection.</p>
              <div className="mt-4 text-xs font-bold text-emerald-700 flex items-center gap-1">
                Enter as Johnathan Hayes &rarr;
              </div>
            </button>

            <button
              onClick={() => quickLogin('staff')}
              className="p-6 rounded-2xl bg-sky-50/40 border border-sky-200 hover:border-sky-400 hover:bg-sky-50 transition text-left group shadow-sm"
            >
              <div className="w-10 h-10 rounded-xl bg-sky-100 text-sky-700 flex items-center justify-center mb-4 group-hover:scale-110 transition">
                <CheckCircle className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-slate-900 mb-1">Valet Staff Portal</h3>
              <p className="text-xs text-slate-600">Vehicle check-in wizard, multi-angle photos, slot assignment, and retrieval queue.</p>
              <div className="mt-4 text-xs font-bold text-sky-700 flex items-center gap-1">
                Enter as Marcus Rivera &rarr;
              </div>
            </button>

            <button
              onClick={() => quickLogin('admin')}
              className="p-6 rounded-2xl bg-rose-50/40 border border-rose-200 hover:border-rose-400 hover:bg-rose-50 transition text-left group shadow-sm"
            >
              <div className="w-10 h-10 rounded-xl bg-rose-100 text-rose-700 flex items-center justify-center mb-4 group-hover:scale-110 transition">
                <Shield className="w-5 h-5" />
              </div>
              <h3 className="text-lg font-bold text-slate-900 mb-1">Chief Admin Portal</h3>
              <p className="text-xs text-slate-600">KPIs, Recharts AI analytics, real-time security alerts resolution, and audit logs.</p>
              <div className="mt-4 text-xs font-bold text-rose-700 flex items-center gap-1">
                Enter as Alexander Vance &rarr;
              </div>
            </button>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-slate-200 bg-slate-50 py-8 px-6 text-center text-xs text-slate-500">
        <p className="font-semibold text-slate-700">AI-Powered Valet Transparency and Vehicle Security Platform &bull; BTech CSE Major Project</p>
        <p className="mt-1 font-mono text-slate-400">FastAPI &bull; React &bull; YOLOv8 &bull; OpenCV &bull; Scikit-Learn &bull; MySQL / SQLite</p>
      </footer>
    </div>
  );
};

export default LandingPage;
