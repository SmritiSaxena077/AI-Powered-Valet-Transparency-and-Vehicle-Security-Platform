import React from 'react';
import { Link } from 'react-router-dom';
import Navbar from '../components/Navbar';
import { Shield, AlertTriangle, CheckCircle2, ArrowRight } from 'lucide-react';

const AboutPage = () => {
  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900 flex flex-col font-sans">
      <Navbar />
      <main className="flex-1 max-w-5xl mx-auto px-6 py-12 space-y-12">
        <div className="text-center space-y-3">
          <span className="text-xs font-mono uppercase tracking-widest text-sky-600 font-bold">Problem Statement</span>
          <h1 className="text-3xl sm:text-5xl font-extrabold text-slate-900">Why Traditional Valet Parking Needs AI</h1>
          <p className="text-slate-400 max-w-2xl mx-auto text-sm sm:text-base">
            Every day, millions of vehicle owners hand their car keys to valets with zero digital transparency.
            We address the three critical failure modes of conventional valet services.
          </p>
        </div>

        {/* 3 Major Problems Grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="p-6 rounded-2xl glass-panel border border-rose-500/30 space-y-3">
            <div className="w-10 h-10 rounded-xl bg-rose-500/10 text-rose-400 flex items-center justify-center font-bold">1</div>
            <h3 className="text-lg font-bold text-white">Untracked Parking Locations</h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              Customers have no idea where their vehicle is being taken. Cars are often parked on public streets or unsecured backlots without the owner's knowledge.
            </p>
          </div>

          <div className="p-6 rounded-2xl glass-panel border border-amber-500/30 space-y-3">
            <div className="w-10 h-10 rounded-xl bg-amber-500/10 text-amber-400 flex items-center justify-center font-bold">2</div>
            <h3 className="text-lg font-bold text-white">Unverified Damage & Joyrides</h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              When damage occurs, it turns into an unverifiable dispute between customer and facility. Vehicles are also vulnerable to unauthorized employee joyrides.
            </p>
          </div>

          <div className="p-6 rounded-2xl glass-panel border border-blue-500/30 space-y-3">
            <div className="w-10 h-10 rounded-xl bg-blue-500/10 text-blue-400 flex items-center justify-center font-bold">3</div>
            <h3 className="text-lg font-bold text-white">Long, Unpredictable Retrieval Times</h3>
            <p className="text-xs text-slate-400 leading-relaxed">
              Customers wait aimlessly in hotel and venue lobbies with zero estimated arrival times, while valets manually search through paper tickets and parking logs.
            </p>
          </div>
        </div>

        {/* Our Solution */}
        <div className="p-8 rounded-2xl glass-panel-glow border border-cyan-500/30 space-y-6">
          <h2 className="text-2xl font-bold text-white flex items-center gap-2">
            <Shield className="w-6 h-6 text-cyan-400" />
            The ValetAI Engineered Solution
          </h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm text-slate-300">
            <div className="flex items-start gap-3">
              <CheckCircle2 className="w-5 h-5 text-cyan-400 flex-shrink-0 mt-0.5" />
              <span><strong>Pre & Post Inspection:</strong> Automated multi-angle image capture and SSIM differential comparison pinpoints scratch and dent accountability.</span>
            </div>
            <div className="flex items-start gap-3">
              <CheckCircle2 className="w-5 h-5 text-cyan-400 flex-shrink-0 mt-0.5" />
              <span><strong>Geofence Sentry:</strong> Continuous Haversine boundary calculations immediately trigger alarms if a vehicle leaves the designated perimeter.</span>
            </div>
            <div className="flex items-start gap-3">
              <CheckCircle2 className="w-5 h-5 text-cyan-400 flex-shrink-0 mt-0.5" />
              <span><strong>Predictive Retrieval:</strong> Trained Random Forest Regressor estimates delivery time down to the minute, prioritizing staff dispatch.</span>
            </div>
            <div className="flex items-start gap-3">
              <CheckCircle2 className="w-5 h-5 text-cyan-400 flex-shrink-0 mt-0.5" />
              <span><strong>Contactless QR Ticket:</strong> Paperless digital ticket provides live status updates directly to the customer's mobile browser.</span>
            </div>
          </div>
        </div>

        <div className="text-center pt-4">
          <Link
            to="/login"
            className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-slate-950 font-bold text-sm shadow-lg shadow-cyan-500/20"
          >
            Experience Live Demonstration
            <ArrowRight className="w-4 h-4" />
          </Link>
        </div>
      </main>
    </div>
  );
};

export default AboutPage;
