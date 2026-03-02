import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  ShieldAlert, Globe, Megaphone, BarChart3,
  TrendingUp, TrendingDown, Minus, ArrowRight,
  AlertTriangle, CheckCircle, Clock, FileWarning
} from 'lucide-react';
import { AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts';
import { fetchDashboard, fetchSentimentTimeseries } from '../api/client';
import StatCard from '../components/StatCard';
import ThreatLevel from '../components/ThreatLevel';
import AIChatBot from '../components/AIChatBot';
import { formatNumber } from '../utils/helpers';

export default function Dashboard() {
  const [data, setData] = useState(null);
  const [timeseries, setTimeseries] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    Promise.all([fetchDashboard(), fetchSentimentTimeseries(48)])
      .then(([dash, ts]) => {
        setData(dash);
        setTimeseries(ts.map((t, i) => ({
          ...t,
          time: new Date(t.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          positive: Math.round(t.positive_pct * 100),
          negative: Math.round(t.negative_pct * 100),
        })).filter((_, i) => i % 3 === 0)); // thin out data points for chart
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return (
      <div className="flex items-center justify-center h-full">
        <div className="text-center">
          <div className="w-10 h-10 border-2 border-coke-red border-t-transparent rounded-full animate-spin mx-auto mb-3" />
          <p className="text-gray-500 text-sm">Loading Command Center...</p>
        </div>
      </div>
    );
  }

  if (!data) return <div className="p-8 text-gray-500">Failed to load dashboard data. Is the backend running?</div>;

  const TrendIcon = data.sentiment.trend === 'up' ? TrendingUp :
                    data.sentiment.trend === 'down' ? TrendingDown : Minus;
  const trendColor = data.sentiment.trend === 'up' ? 'text-green-400' :
                     data.sentiment.trend === 'down' ? 'text-red-400' : 'text-gray-400';

  return (
    <div className="p-4 sm:p-6 space-y-4 sm:space-y-6 max-w-[1600px] mx-auto">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-1">
        <div>
          <h1 className="text-xl sm:text-2xl font-black tracking-tight text-gray-800">
            Coca-Cousin Command Center
          </h1>
          <p className="text-xs sm:text-sm text-gray-500 mt-1">
            Real-time brand protection intelligence
          </p>
        </div>
        <div className="sm:text-right">
          <p className="text-[10px] sm:text-xs text-gray-400">Last updated</p>
          <p className="text-[10px] sm:text-xs text-gray-500">{new Date(data.last_updated).toLocaleString()}</p>
        </div>
      </div>

      {/* Top Row: Threat Level + Key Stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
        <div className="col-span-2 lg:col-span-1">
          <ThreatLevel level={data.threat_level} />
        </div>
        <StatCard
          icon={ShieldAlert}
          label="Counterfeits Flagged"
          value={data.counterfeit.total_flagged}
          subtitle={`${data.counterfeit.removed} removed · ${data.counterfeit.takedowns_sent} takedowns sent`}
          color="text-red-400"
        />
        <div className="hidden sm:block"><StatCard
          icon={Globe}
          label="Phishing Domains"
          value={data.domains.total_flagged}
          subtitle={`${data.domains.high_risk} high risk · ${data.domains.new_this_week} new this week`}
          color="text-orange-400"
        /></div>
        <div className="hidden sm:block"><StatCard
          icon={Megaphone}
          label="Ambush Incidents"
          value={data.ambush.total_incidents}
          subtitle={`${data.ambush.critical} critical · ${formatNumber(data.ambush.total_reach)} total reach`}
          color="text-purple-400"
        /></div>
      </div>

      {/* Second Row: Sentiment + Live Match */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 sm:gap-4">
        {/* Sentiment Chart */}
        <div className="lg:col-span-2 glass-card rounded-xl p-4 sm:p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-gray-800">Sentiment Trend (48h)</h2>
              <div className="flex items-center gap-2 mt-1">
                <span className="text-2xl font-bold text-green-400">
                  {data.sentiment.positive_pct}%
                </span>
                <span className="text-sm text-gray-500">positive</span>
                <TrendIcon className={`w-4 h-4 ${trendColor}`} />
                <span className={`text-xs ${trendColor}`}>
                  {data.sentiment.trend_change_pct > 0 ? '+' : ''}{data.sentiment.trend_change_pct}%
                </span>
              </div>
            </div>
            <Link
              to="/sentiment"
              className="flex items-center gap-1 text-xs text-gray-400 hover:text-gray-700 transition-colors"
            >
              View Details <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={timeseries}>
                <defs>
                  <linearGradient id="positiveGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#22c55e" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#22c55e" stopOpacity={0} />
                  </linearGradient>
                  <linearGradient id="negativeGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <XAxis dataKey="time" tick={{ fill: '#94a3b8', fontSize: 10 }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
                <YAxis domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 10 }} axisLine={false} tickLine={false} width={30} />
                <Tooltip
                  contentStyle={{ backgroundColor: '#ffffff', border: '1px solid #C8DEF5', borderRadius: 8, fontSize: 12, color: '#334155' }}
                  labelStyle={{ color: '#64748b' }}
                />
                <Area type="monotone" dataKey="positive" stroke="#22c55e" fill="url(#positiveGradient)" strokeWidth={2} name="Positive %" />
                <Area type="monotone" dataKey="negative" stroke="#ef4444" fill="url(#negativeGradient)" strokeWidth={2} name="Negative %" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* AI Assistant */}
        <AIChatBot />
      </div>

      {/* Module Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 sm:gap-4">
        {/* Counterfeit Module */}
        <Link to="/counterfeit" className="glass-card rounded-xl p-5 hover:border-coke-red/30 transition-colors group">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <ShieldAlert className="w-5 h-5 text-red-400" />
              <h3 className="text-sm font-semibold text-gray-800">Counterfeit Detection</h3>
            </div>
            <ArrowRight className="w-4 h-4 text-gray-400 group-hover:text-gray-700 transition-colors" />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div className="bg-red-50 rounded-lg p-2.5 text-center">
              <AlertTriangle className="w-4 h-4 text-red-400 mx-auto mb-1" />
              <p className="text-lg font-bold text-gray-800">{data.counterfeit.high_risk}</p>
              <p className="text-[10px] text-gray-500">High Risk</p>
            </div>
            <div className="bg-orange-50 rounded-lg p-2.5 text-center">
              <Clock className="w-4 h-4 text-orange-400 mx-auto mb-1" />
              <p className="text-lg font-bold text-gray-800">{data.counterfeit.takedowns_sent}</p>
              <p className="text-[10px] text-gray-500">Takedowns</p>
            </div>
            <div className="bg-green-50 rounded-lg p-2.5 text-center">
              <CheckCircle className="w-4 h-4 text-green-400 mx-auto mb-1" />
              <p className="text-lg font-bold text-gray-800">{data.counterfeit.removed}</p>
              <p className="text-[10px] text-gray-500">Removed</p>
            </div>
          </div>
        </Link>

        {/* Domain Module */}
        <Link to="/domains" className="glass-card rounded-xl p-5 hover:border-orange-500/30 transition-colors group">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Globe className="w-5 h-5 text-orange-400" />
              <h3 className="text-sm font-semibold text-gray-800">Domain & Phishing Monitoring</h3>
            </div>
            <ArrowRight className="w-4 h-4 text-gray-400 group-hover:text-gray-700 transition-colors" />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div className="bg-orange-50 rounded-lg p-2.5 text-center">
              <FileWarning className="w-4 h-4 text-orange-400 mx-auto mb-1" />
              <p className="text-lg font-bold text-gray-800">{data.domains.high_risk}</p>
              <p className="text-[10px] text-gray-500">High Risk</p>
            </div>
            <div className="bg-yellow-50 rounded-lg p-2.5 text-center">
              <Clock className="w-4  text-yellow-500 mx-auto mb-1" />
              <p className="text-lg font-bold text-gray-800">{data.domains.new_this_week}</p>
              <p className="text-[10px] text-gray-500">New This Week</p>
            </div>
            <div className="bg-green-50 rounded-lg p-2.5 text-center">
              <CheckCircle className="w-4 h-4 text-green-400 mx-auto mb-1" />
              <p className="text-lg font-bold text-gray-800">{data.domains.takedowns_initiated}</p>
              <p className="text-[10px] text-gray-500">Takedowns</p>
            </div>
          </div>
        </Link>

        {/* Ambush Module */}
        <Link to="/ambush" className="glass-card rounded-xl p-5 hover:border-purple-500/30 transition-colors group">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Megaphone className="w-5 h-5 text-purple-400" />
              <h3 className="text-sm font-semibold text-gray-800">Ambush Marketing Detection</h3>
            </div>
            <ArrowRight className="w-4 h-4 text-gray-400 group-hover:text-gray-700 transition-colors" />
          </div>
          <div className="space-y-2">
            {data.ambush.total_reach > 0 && (
              <div className="flex justify-between items-center text-sm">
                <span className="text-gray-500">Total audience reach</span>
                <span className="font-bold text-purple-400">{formatNumber(data.ambush.total_reach)}</span>
              </div>
            )}
            <div className="flex justify-between items-center text-sm">
                <span className="text-gray-500">Legal actions active</span>
              <span className="font-bold text-yellow-500">{data.ambush.legal_actions}</span>
            </div>
            <div className="flex justify-between items-center text-sm">
              <span className="text-gray-500">Top offender</span>
              <span className="font-bold text-gray-800">{data.ambush.top_brand || 'None'}</span>
            </div>
          </div>
        </Link>

        {/* Sentiment Module */}
        <Link to="/sentiment" className="glass-card rounded-xl p-5 hover:border-green-500/30 transition-colors group">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <BarChart3 className="w-5 h-5 text-green-400" />
              <h3 className="text-sm font-semibold text-gray-800">Sentiment & Crisis Monitor</h3>
            </div>
            <ArrowRight className="w-4 h-4 text-gray-400 group-hover:text-gray-700 transition-colors" />
          </div>
          <div className="space-y-2">
            <div className="flex justify-between items-center text-sm">
              <span className="text-gray-500">Posts/hour</span>
              <span className="font-bold text-gray-800">{formatNumber(data.sentiment.posts_per_hour)}</span>
            </div>
            <div className="flex justify-between items-center text-sm">
              <span className="text-gray-500">Crisis status</span>
              <span className={`font-bold ${data.crisis.is_active ? 'text-red-400' : 'text-green-400'}`}>
                {data.crisis.is_active ? `ACTIVE — ${data.crisis.severity}` : 'All Clear'}
              </span>
            </div>
            <div className="flex flex-wrap gap-1.5">
              {data.sentiment.top_topics?.map(t => (
                <span key={t} className="px-2 py-0.5 bg-coke-sky/20 rounded text-[10px] text-gray-500">{t}</span>
              ))}
            </div>
          </div>
        </Link>
      </div>
    </div>
  );
}
