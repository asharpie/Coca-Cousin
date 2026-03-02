import { useState, useEffect, useRef, useCallback } from 'react';
import {
  ShieldAlert, Eye, ExternalLink, ChevronDown, ChevronUp,
  AlertTriangle, RefreshCw, Globe, TrendingUp
} from 'lucide-react';
import { PieChart, Pie, Cell, Tooltip, ResponsiveContainer } from 'recharts';
import {
  fetchAmbushIncidents, fetchAmbushSummary,
  fetchAmbushScanStatus, rescanAmbush
} from '../api/client';
import StatCard from '../components/StatCard';
import { LevelBadge } from '../components/Badges';
import { timeAgo } from '../utils/helpers';

const BRAND_COLORS = {
  'Pepsi': '#0066cc',
  'Red Bull': '#ffd700',
  'Monster Energy': '#00ff00',
  'Dr Pepper': '#800020',
  'Mountain Dew': '#76b041',
  'Gatorade': '#f57e25',
  '7UP': '#00a651',
  'Celsius': '#e8491d',
  'Prime': '#00c2ff',
};

const PIE_COLORS = ['#ef4444', '#f59e0b', '#3b82f6', '#10b981', '#8b5cf6', '#ec4899', '#14b8a6', '#f97316', '#06b6d4', '#6366f1'];

export default function AmbushMarketing() {
  const [incidents, setIncidents] = useState([]);
  const [summary, setSummary] = useState(null);
  const [scanning, setScanning] = useState(false);
  const [hasData, setHasData] = useState(false);
  const [scannedAt, setScannedAt] = useState(null);
  const [expandedId, setExpandedId] = useState(null);
  const [brandFilter, setBrandFilter] = useState('');

  const wasScanning = useRef(false);

  const loadData = useCallback(() => {
    const params = brandFilter ? { brand: brandFilter } : undefined;
    Promise.all([
      fetchAmbushIncidents(params),
      fetchAmbushSummary(),
    ])
      .then(([inc, sum]) => {
        setIncidents(inc);
        setSummary(sum);
        if (sum && sum.total_incidents > 0) setHasData(true);
      })
      .catch(console.error);
  }, [brandFilter]);

  // Poll scan status every 2s
  useEffect(() => {
    let timer;
    function poll() {
      fetchAmbushScanStatus()
        .then(status => {
          setScanning(status.scanning);
          if (status.scanned_at) setScannedAt(status.scanned_at);
          if (status.has_data) setHasData(true);
          if (wasScanning.current && !status.scanning) {
            loadData();
          }
          wasScanning.current = status.scanning;
        })
        .catch(() => {});
      timer = setTimeout(poll, 2000);
    }
    poll();
    return () => clearTimeout(timer);
  }, [loadData]);

  // Load data on mount and when filter changes
  useEffect(() => { loadData(); }, [loadData]);

  const handleRescan = async () => {
    try {
      await rescanAmbush();
    } catch (e) {
      console.error(e);
    }
  };

  // Build pie chart data
  const brandPieData = summary?.by_brand
    ? Object.entries(summary.by_brand).map(([name, value]) => ({ name, value }))
    : [];
  const platformPieData = summary?.by_platform
    ? Object.entries(summary.by_platform).map(([name, value]) => ({ name, value }))
    : [];

  const allBrands = summary?.by_brand ? Object.keys(summary.by_brand) : [];

  return (
    <div className="p-4 sm:p-6 space-y-4 sm:space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <ShieldAlert className="w-6 h-6 sm:w-8 sm:h-8 text-orange-500" />
          <div>
            <h1 className="text-lg sm:text-2xl font-bold text-gray-800">Ambush Marketing Detection</h1>
            <p className="text-gray-500 text-xs sm:text-sm hidden sm:block">Real-time monitoring of competitor brand activity near World Cup events</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {scannedAt && (
            <span className="text-xs text-gray-500">
              Last scan: {timeAgo(scannedAt)}
            </span>
          )}
          <button
            onClick={handleRescan}
            disabled={scanning}
            className="flex items-center gap-2 px-4 py-2 bg-orange-600 hover:bg-orange-700 text-white rounded-lg text-sm font-medium disabled:opacity-50 transition-colors"
          >
            <RefreshCw className={`w-4 h-4 ${scanning ? 'animate-spin' : ''}`} />
            {scanning ? 'Scanning...' : 'Rescan'}
          </button>
        </div>
      </div>

      {/* Scanning / no-data banner */}
      {scanning && (
        <div className="bg-orange-500/10 border border-orange-500/30 rounded-lg p-4 flex items-center gap-3">
          <RefreshCw className="w-5 h-5 text-orange-400 animate-spin" />
          <div>
            <p className="text-orange-500 font-medium">Scanning for ambush marketing activity...</p>
            <p className="text-orange-500/70 text-sm">
              {hasData
                ? 'Refreshing data in the background. Current results shown below.'
                : 'Searching Reddit and Google News for competitor brand activity. This may take a minute.'}
            </p>
          </div>
        </div>
      )}

      {!hasData && !scanning && (
        <div className="bg-white border border-coke-border rounded-lg p-8 text-center">
          <ShieldAlert className="w-12 h-12 text-gray-400 mx-auto mb-3" />
          <p className="text-gray-500">No ambush marketing data yet. A scan will start automatically.</p>
        </div>
      )}

      {/* Stats */}
      {summary && summary.total_incidents > 0 && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 sm:gap-4">
          <StatCard
            label="Total Incidents"
            value={summary.total_incidents}
            icon={ShieldAlert}
            color="text-orange-400"
          />
          <StatCard
            label="Critical / High"
            value={`${summary.critical || 0} / ${summary.high || 0}`}
            icon={AlertTriangle}
            color="text-red-400"
          />
          <StatCard
            label="Brands Detected"
            value={Object.keys(summary.by_brand || {}).length}
            icon={Eye}
            color="text-blue-400"
          />
          <StatCard
            label="Est. Total Reach"
            value={summary.total_reach ? `${(summary.total_reach / 1000).toFixed(0)}K` : '0'}
            icon={TrendingUp}
            color="text-purple-400"
          />
        </div>
      )}

      {/* Charts + Brand Filters */}
      {hasData && (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 sm:gap-6">
          {/* Pie: By Brand */}
          {brandPieData.length > 0 && (
            <div className="bg-white border border-coke-border rounded-lg p-4">
              <h3 className="text-gray-800 font-semibold mb-3">Incidents by Brand</h3>
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie
                    data={brandPieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={80}
                    label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
                  >
                    {brandPieData.map((entry, i) => (
                      <Cell key={i} fill={BRAND_COLORS[entry.name] || PIE_COLORS[i % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Pie: By Platform */}
          {platformPieData.length > 0 && (
            <div className="bg-white border border-coke-border rounded-lg p-4">
              <h3 className="text-gray-800 font-semibold mb-3">Incidents by Platform</h3>
              <ResponsiveContainer width="100%" height={220}>
                <PieChart>
                  <Pie
                    data={platformPieData}
                    dataKey="value"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={80}
                    label={({ name, percent }) => `${name} ${(percent * 100).toFixed(0)}%`}
                  >
                    {platformPieData.map((_, i) => (
                      <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Brand filter buttons */}
          <div className="bg-white border border-coke-border rounded-lg p-4">
            <h3 className="text-gray-800 font-semibold mb-3">Filter by Brand</h3>
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => setBrandFilter('')}
                className={`px-3 py-1.5 rounded text-xs font-medium transition-colors ${
                  !brandFilter
                    ? 'bg-orange-600 text-white'
                    : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                }`}
              >
                All Brands
              </button>
              {allBrands.map(brand => (
                <button
                  key={brand}
                  onClick={() => setBrandFilter(brand === brandFilter ? '' : brand)}
                  className={`px-3 py-1.5 rounded text-xs font-medium transition-colors ${
                    brandFilter === brand
                      ? 'text-white'
                      : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
                  }`}
                  style={brandFilter === brand ? { backgroundColor: BRAND_COLORS[brand] || '#f97316' } : {}}
                >
                  {brand} ({summary?.by_brand?.[brand] || 0})
                </button>
              ))}
            </div>
            {summary && (
              <div className="mt-4 pt-3 border-t border-coke-border text-xs text-gray-500 space-y-1">
                <p>Reddit: {summary.reddit_count || 0} incidents</p>
                <p>News: {summary.news_count || 0} incidents</p>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Incident List */}
      {incidents.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-lg font-semibold text-gray-800">
            Detected Incidents ({incidents.length})
          </h2>
          {incidents.map((inc) => {
            const isExpanded = expandedId === inc.id;
            return (
              <div
                key={inc.id}
                className="bg-white border border-coke-border rounded-lg overflow-hidden hover:border-gray-300 transition-colors"
              >
                {/* Header row */}
                <button
                  onClick={() => setExpandedId(isExpanded ? null : inc.id)}
                  className="w-full flex items-center justify-between p-4 text-left"
                >
                  <div className="flex items-center gap-3 flex-1 min-w-0">
                    <div
                      className="w-3 h-3 rounded-full flex-shrink-0"
                      style={{ backgroundColor: BRAND_COLORS[inc.brand] || '#f97316' }}
                    />
                    <div className="flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-medium text-gray-800">{inc.brand}</span>
                        <span className="text-xs text-gray-500">on {inc.platform}</span>
                        <LevelBadge level={inc.risk_level} />
                        {inc.risk_score && (
                          <span className="text-xs text-gray-500">Score: {inc.risk_score}</span>
                        )}
                      </div>
                      <p className="text-sm text-gray-500 truncate mt-1">{inc.content_text}</p>
                    </div>
                  </div>
                  <div className="flex items-center gap-3 ml-3">
                    {inc.reach_estimate > 0 && (
                      <span className="text-xs text-gray-500 hidden sm:inline">
                        ~{(inc.reach_estimate / 1000).toFixed(0)}K reach
                      </span>
                    )}
                    {isExpanded
                      ? <ChevronUp className="w-4 h-4 text-gray-500" />
                      : <ChevronDown className="w-4 h-4 text-gray-500" />
                    }
                  </div>
                </button>

                {/* Expanded detail */}
                {isExpanded && (
                  <div className="px-4 pb-4 border-t border-coke-border pt-3 space-y-3">
                    <div>
                      <p className="text-sm text-gray-800 font-medium">{inc.content_text}</p>
                      {inc.body && <p className="text-sm text-gray-500 mt-1">{inc.body}</p>}
                    </div>

                    <div className="bg-gray-50 rounded p-3">
                      <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Association Type</p>
                      <p className="text-sm text-orange-500">{inc.association_type}</p>
                    </div>

                    {inc.flags && inc.flags.length > 0 && (
                      <div className="bg-gray-50 rounded p-3">
                        <p className="text-xs text-gray-500 uppercase tracking-wide mb-1">Detection Signals</p>
                        <ul className="space-y-1">
                          {inc.flags.map((flag, i) => (
                            <li key={i} className="text-sm text-gray-600 flex items-start gap-2">
                              <AlertTriangle className="w-3 h-3 text-orange-400 mt-1 flex-shrink-0" />
                              {flag}
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}

                    <div className="flex flex-wrap gap-4 text-xs text-gray-500">
                      {inc.source && (
                        <span className="flex items-center gap-1">
                          <Globe className="w-3 h-3" />
                          {inc.source === 'reddit' ? 'Reddit' : 'Google News'}
                        </span>
                      )}
                      {inc.subreddit && <span>{inc.subreddit}</span>}
                      {inc.author && <span>{inc.author}</span>}
                      {inc.location_city && (
                        <span>📍 {inc.location_city}{inc.location_stadium ? ` (${inc.location_stadium})` : ''}</span>
                      )}
                      {inc.detected_at && <span>{timeAgo(inc.detected_at)}</span>}
                      {inc.engagement > 0 && (
                        <span>⬆ {inc.upvotes} · 💬 {inc.comments}</span>
                      )}
                    </div>

                    {inc.content_url && (
                      <a
                        href={inc.content_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-sm text-blue-500 hover:text-blue-600"
                      >
                        <ExternalLink className="w-3 h-3" />
                        View source
                      </a>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
