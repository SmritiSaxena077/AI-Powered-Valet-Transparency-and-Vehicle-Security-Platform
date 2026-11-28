import React, { useState, useEffect } from 'react';
import { adminService } from '../../services/api';
import { FileText, Download, ShieldCheck, Clock } from 'lucide-react';

const Reports = () => {
  const [logs, setLogs] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    adminService.getLogs(60)
      .then((res) => setLogs(res.data))
      .catch((err) => console.error(err))
      .finally(() => setLoading(false));
  }, []);

  const handleExportCSV = () => {
    if (logs.length === 0) return;
    const headers = ['ID', 'Action', 'Entity Type', 'Details', 'Timestamp'];
    const rows = logs.map(l => [
      l.id,
      `"${l.action}"`,
      `"${l.entity_type || ''}"`,
      `"${(l.details || '').replace(/"/g, '""')}"`,
      `"${l.created_at}"`
    ]);
    const csvContent = 'data:text/csv;charset=utf-8,' + [headers.join(','), ...rows.map(r => r.join(','))].join('\n');
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `valet_audit_logs_${Date.now()}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold text-white flex items-center gap-2">
            <FileText className="w-6 h-6 text-cyan-400" />
            Compliance Audit Trail & Incident Logs
          </h1>
          <p className="text-xs text-slate-400">
            Immutable system logs covering ticket creation, check-in inspections, geofence breaches, and returns
          </p>
        </div>

        <button
          onClick={handleExportCSV}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-slate-900 border border-slate-700 hover:border-cyan-400 text-xs font-semibold text-slate-200 transition"
        >
          <Download className="w-4 h-4 text-cyan-400" />
          Export Audit Log (CSV)
        </button>
      </div>

      <div className="rounded-2xl glass-panel border border-slate-800 overflow-hidden shadow-xl">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-900/80 border-b border-slate-800 text-slate-400 font-mono uppercase">
              <tr>
                <th className="py-3.5 px-4">Log ID</th>
                <th className="py-3.5 px-4">Action Event</th>
                <th className="py-3.5 px-4">Entity</th>
                <th className="py-3.5 px-4">Audit Details</th>
                <th className="py-3.5 px-4">Timestamp</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/60 text-slate-300">
              {logs.map((l) => (
                <tr key={l.id} className="hover:bg-slate-850/50 transition">
                  <td className="py-3.5 px-4 font-mono text-cyan-400 font-bold">#{l.id}</td>
                  <td className="py-3.5 px-4 font-mono font-semibold text-white">
                    <span className="px-2 py-0.5 rounded bg-slate-800 text-cyan-300 border border-slate-700">
                      {l.action}
                    </span>
                  </td>
                  <td className="py-3.5 px-4 font-mono uppercase text-slate-400">{l.entity_type || 'SYSTEM'}</td>
                  <td className="py-3.5 px-4 max-w-md text-slate-300">{l.details}</td>
                  <td className="py-3.5 px-4 font-mono text-slate-500 text-[11px]">
                    {new Date(l.created_at).toLocaleString()}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
};

export default Reports;
