import { getRiskColor, getRiskLabel, getStatusBadge, formatCurrency, timeAgo } from '../utils/helpers';

export default function RiskBadge({ score }) {
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-bold ${getRiskColor(score)}`}>
      {score}
      <span className="font-normal opacity-70">/ 100</span>
    </span>
  );
}

export function StatusBadge({ status }) {
  const label = status?.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
  return (
    <span className={`inline-block px-2 py-0.5 rounded text-xs font-medium border ${getStatusBadge(status)}`}>
      {label}
    </span>
  );
}

export function LevelBadge({ level }) {
  const colors = {
    critical: 'bg-red-500/20 text-red-600 border-red-500/30',
    high: 'bg-orange-500/20 text-orange-500 border-orange-500/30',
    medium: 'bg-yellow-500/20 text-yellow-600 border-yellow-500/30',
    low: 'bg-green-500/20 text-green-600 border-green-500/30',
  };
  return (
    <span className={`inline-block px-2 py-0.5 rounded text-xs font-bold uppercase border ${colors[level] || ''}`}>
      {level}
    </span>
  );
}
