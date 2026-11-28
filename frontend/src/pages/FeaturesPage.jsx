import React from 'react';
import Navbar from '../components/Navbar';
import { Eye, Navigation, Clock, Cpu, CheckCircle } from 'lucide-react';

const FeaturesPage = () => {
  return (
    <div className="min-h-screen bg-[#F8FAFC] text-slate-900 flex flex-col font-sans">
      <Navbar />
      <main className="flex-1 max-w-5xl mx-auto px-6 py-12 space-y-12">
        <div className="text-center space-y-3">
          <span className="text-xs font-mono uppercase tracking-widest text-sky-600 font-bold">Technical Deep-Dive</span>
          <h1 className="text-3xl sm:text-5xl font-extrabold text-slate-900">The Three Core AI/ML Modules</h1>
          <p className="text-slate-400 max-w-2xl mx-auto text-sm">
            Independent, highly integrated Python machine learning modules connected directly to FastAPI REST backends.
          </p>
        </div>

        {/* Feature 1 */}
        <div className="p-8 rounded-2xl glass-panel border border-slate-800 space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-cyan-500/20 text-cyan-400 flex items-center justify-center">
              <Eye className="w-5 h-5" />
            </div>
            <div>
              <span className="text-xs font-mono text-cyan-400 uppercase font-semibold">Module 1</span>
              <h2 className="text-xl font-bold text-white">Automated Vehicle Condition Assessment (OpenCV & YOLOv8)</h2>
            </div>
          </div>
          <p className="text-sm text-slate-300 leading-relaxed">
            During check-in, the valet staff captures 4 high-resolution angle photographs (Front, Rear, Left, Right).
            The Python Computer Vision engine applies bilateral filtering, morphological black-hat gradient analysis, and contour aspect ratio filtering (with native YOLOv8 architecture integration).
            During checkout, the system uses ORB feature descriptors and Homography warp matrices to align perspectives, then generates SSIM differential heatmaps to isolate any damages introduced during parking.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs font-mono text-slate-400">
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-cyan-400 block font-bold">damage_detection.py</span>
              YOLOv8 + CV Heuristics
            </div>
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-cyan-400 block font-bold">image_processing.py</span>
              ORB Alignment & SSIM Diff
            </div>
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-cyan-400 block font-bold">Inspection Dashboard</span>
              Side-by-Side Visual Diff
            </div>
          </div>
        </div>

        {/* Feature 2 */}
        <div className="p-8 rounded-2xl glass-panel border border-slate-800 space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-blue-500/20 text-blue-400 flex items-center justify-center">
              <Navigation className="w-5 h-5" />
            </div>
            <div>
              <span className="text-xs font-mono text-blue-400 uppercase font-semibold">Module 2</span>
              <h2 className="text-xl font-bold text-white">Geospatial Anomaly & Joyride Detection (GPS & Geofencing)</h2>
            </div>
          </div>
          <p className="text-sm text-slate-300 leading-relaxed">
            Continuously monitors vehicle coordinates against a 400-meter circular radius and designated polygonal parking corridor using the Haversine great-circle formula and ray-casting algorithms.
            Telemetry is evaluated in real-time for speed violations (&gt;35 km/h in facility) and rapid acceleration spikes (&gt;15 km/h/s), immediately dispatching high-priority security notifications to both the customer and facility managers.
            Includes a built-in GPS trajectory simulator demonstrating both normal parking and perimeter breach scenarios.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs font-mono text-slate-400">
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-blue-400 block font-bold">geofencing.py</span>
              Haversine & Ray-casting
            </div>
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-blue-400 block font-bold">joyride_detection.py</span>
              Speed & Acceleration Sentry
            </div>
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-blue-400 block font-bold">gps_tracking.py</span>
              High-Fidelity GPS Simulator
            </div>
          </div>
        </div>

        {/* Feature 3 */}
        <div className="p-8 rounded-2xl glass-panel border border-slate-800 space-y-4">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-purple-500/20 text-purple-400 flex items-center justify-center">
              <Clock className="w-5 h-5" />
            </div>
            <div>
              <span className="text-xs font-mono text-purple-400 uppercase font-semibold">Module 3</span>
              <h2 className="text-xl font-bold text-white">Predictive Vehicle Retrieval (Machine Learning Regression)</h2>
            </div>
          </div>
          <p className="text-sm text-slate-300 leading-relaxed">
            Replaces chaotic guess-and-check waiting lines with an ensemble machine learning model (RandomForestRegressor, 120 estimators).
            Features include parking slot traversal distance, floor level (ground vs subterranean basement), vehicle class, current valet queue depth, hour of day, and attendant experience metrics.
            Achieves an R² score of 0.888 with an MAE of 1.1 minutes, outperforming linear baseline models by over 42%.
          </p>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2 text-xs font-mono text-slate-400">
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-purple-400 block font-bold">retrieval_prediction.py</span>
              Real-Time Inference Service
            </div>
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-purple-400 block font-bold">model_training.py</span>
              RF vs Linear Benchmark
            </div>
            <div className="p-3 rounded-lg bg-slate-900 border border-slate-800">
              <span className="text-purple-400 block font-bold">Priority Engine</span>
              High / Medium / Normal Queue
            </div>
          </div>
        </div>
      </main>
    </div>
  );
};

export default FeaturesPage;
