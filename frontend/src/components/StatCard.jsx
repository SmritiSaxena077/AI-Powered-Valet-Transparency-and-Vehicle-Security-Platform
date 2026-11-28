import React from 'react';

const StatCard = ({ title, value, subtext, icon: Icon, trend, variant = 'cyan' }) => {
  const variantStyles = {
    cyan: 'border-sky-200 text-sky-600',
    emerald: 'border-emerald-200 text-emerald-600',
    rose: 'border-rose-200 text-rose-600',
    amber: 'border-amber-200 text-amber-600',
    violet: 'border-indigo-200 text-indigo-600'
  };

  const iconBgStyles = {
    cyan: 'bg-sky-50 border-sky-200 text-sky-600',
    emerald: 'bg-emerald-50 border-emerald-200 text-emerald-600',
    rose: 'bg-rose-50 border-rose-200 text-rose-600',
    amber: 'bg-amber-50 border-amber-200 text-amber-600',
    violet: 'bg-indigo-50 border-indigo-200 text-indigo-600'
  };

  const currentVariant = variantStyles[variant] || variantStyles.cyan;
  const currentIconBg = iconBgStyles[variant] || iconBgStyles.cyan;

  return (
    <div className={`p-5 rounded-2xl glass-panel border ${currentVariant} transition hover:shadow-lg`}>
      <div className="flex items-center justify-between mb-3">
        <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">{title}</span>
        {Icon && (
          <div className={`w-9 h-9 rounded-xl border flex items-center justify-center ${currentIconBg}`}>
            <Icon className="w-5 h-5" />
          </div>
        )}
      </div>

      <div className="flex items-baseline gap-2">
        <span className="text-2xl lg:text-3xl font-extrabold tracking-tight text-slate-900">{value}</span>
        {trend && (
          <span className="text-xs font-semibold text-emerald-600 font-mono">
            {trend}
          </span>
        )}
      </div>

      {subtext && <p className="text-xs text-slate-500 mt-1">{subtext}</p>}
    </div>
  );
};

export default StatCard;
