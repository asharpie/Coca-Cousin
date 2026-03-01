import { Activity, Radio } from 'lucide-react';
import { formatNumber } from '../utils/helpers';

export default function LiveMatchFeed({ data }) {
  if (!data) return null;

  return (
    <div className="glass-card rounded-xl p-5 border border-coke-red/20">
      <div className="flex items-center gap-2 mb-3">
        <Radio className="w-4 h-4 text-red-400 animate-pulse-dot" />
        <span className="text-xs font-semibold text-red-400 uppercase tracking-wider">Live Match Feed</span>
      </div>

      <div className="flex items-center justify-between mb-4">
        <div>
          <h3 className="text-lg font-bold text-gray-800">{data.match}</h3>
          <p className="text-xs text-gray-500">{data.stadium} — {data.city}</p>
        </div>
        <div className="text-right">
          <p className="text-xs text-gray-500">{data.status}</p>
          <p className="text-xl font-bold text-gray-800">{data.score}</p>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-3">
        <div className="bg-gray-100 rounded-lg p-3 text-center">
          <p className="text-xs text-gray-500">Social Volume</p>
          <p className="text-sm font-bold text-gray-800">{data.social_volume}</p>
        </div>
        <div className="bg-gray-100 rounded-lg p-3 text-center">
          <p className="text-xs text-gray-500">Sentiment</p>
          <p className="text-sm font-bold text-green-500">{data.sentiment_positive_pct}% pos</p>
        </div>
        <div className="bg-gray-100 rounded-lg p-3 text-center">
          <p className="text-xs text-gray-500">Coke Mentions</p>
          <p className="text-sm font-bold text-coke-gold">{formatNumber(data.coca_cola_mentions)}</p>
        </div>
      </div>

      {data.top_moment && (
        <div className="mt-3 p-2.5 bg-yellow-500/10 border border-yellow-500/20 rounded-lg">
          <div className="flex items-start gap-2">
            <Activity className="w-3 h-3 text-yellow-400 mt-0.5 shrink-0" />
            <p className="text-xs text-yellow-600">{data.top_moment}</p>
          </div>
        </div>
      )}

      {data.trending_hashtags && (
        <div className="flex flex-wrap gap-1.5 mt-3">
          {data.trending_hashtags.map((tag) => (
            <span key={tag} className="px-2 py-0.5 bg-gray-100 rounded text-xs text-gray-500">
              {tag}
            </span>
          ))}
        </div>
      )}
    </div>
  );
}
