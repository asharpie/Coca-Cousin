import { cn } from '../utils/helpers';

export default function StatCard({ icon: Icon, label, value, subtitle, color = 'text-gray-800', className = '' }) {
  return (
    <div className={cn('glass-card rounded-xl p-3 sm:p-5', className)}>
      <div className="flex items-start justify-between">
        <div className="min-w-0">
          <p className="text-[10px] sm:text-xs font-medium text-gray-500 uppercase tracking-wider truncate">{label}</p>
          <p className={cn('text-lg sm:text-2xl font-bold mt-1', color)}>{value}</p>
          {subtitle && <p className="text-xs text-gray-500 mt-1">{subtitle}</p>}
        </div>
        {Icon && (
          <div className="p-2 rounded-lg bg-gray-100">
            <Icon className={cn('w-5 h-5', color)} />
          </div>
        )}
      </div>
    </div>
  );
}
