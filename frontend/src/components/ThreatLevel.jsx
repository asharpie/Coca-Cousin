import { cn, getLevelBgColor } from '../utils/helpers';
import { AlertTriangle, Shield, ShieldAlert, ShieldCheck } from 'lucide-react';

const icons = {
  low: ShieldCheck,
  medium: Shield,
  high: ShieldAlert,
  critical: AlertTriangle,
};

const labels = {
  low: 'LOW',
  medium: 'MEDIUM',
  high: 'HIGH',
  critical: 'CRITICAL',
};

const bgGradients = {
  low: 'from-green-100 to-green-50 border-green-400/30',
  medium: 'from-yellow-100 to-yellow-50 border-yellow-400/30',
  high: 'from-orange-100 to-orange-50 border-orange-400/30',
  critical: 'from-red-100 to-red-50 border-red-400/30',
};

const textColors = {
  low: 'text-green-600',
  medium: 'text-yellow-600',
  high: 'text-orange-600',
  critical: 'text-red-600',
};

export default function ThreatLevel({ level = 'medium' }) {
  const Icon = icons[level] || Shield;
  return (
    <div className={cn(
      'rounded-xl p-5 border bg-gradient-to-br',
      bgGradients[level]
    )}>
      <p className="text-xs font-medium text-gray-500 uppercase tracking-wider mb-2">
        Overall Threat Level
      </p>
      <div className="flex items-center gap-3">
        <Icon className={cn('w-8 h-8', textColors[level])} />
        <span className={cn('text-3xl font-black tracking-wide', textColors[level])}>
          {labels[level]}
        </span>
      </div>
    </div>
  );
}
