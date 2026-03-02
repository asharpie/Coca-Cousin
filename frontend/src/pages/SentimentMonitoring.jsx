import { useState, useEffect, useRef, useCallback } from 'react';
import {
  BarChart3, TrendingUp, TrendingDown, Minus,
  MessageCircle, ThumbsUp, ThumbsDown, AlertTriangle,
  Hash, RefreshCw, ShieldAlert, ExternalLink, Search, Siren,
  Brain, Sparkles, Target, Activity
} from 'lucide-react';
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer,
} from 'recharts';
import {
  fetchSentimentSummary, fetchSentimentTimeseries,
  fetchSentimentPosts, fetchCrisisCheck, fetchTrending,
  fetchFraudAlerts, fetchSecurityThreats, fetchAISummary,
  rescanSentiment, fetchScanStatus,
} from '../api/client';
import StatCard from '../components/StatCard';
import { formatNumber, getSentimentBg, getSentimentColor } from '../utils/helpers';

export default function SentimentMonitoring() {
  const [summary, setSummary] = useState(null);
  const [timeseries, setTimeseries] = useState([]);
  const [posts, setPosts] = useState([]);
  const [crisis, setCrisis] = useState(null);
  const [trending, setTrending] = useState([]);
  const [fraudAlerts, setFraudAlerts] = useState([]);
  const [securityThreats, setSecurityThreats] = useState([]);
  const [aiSummary, setAiSummary] = useState(null);
  const [scanning, setScanning] = useState(false);
  const [hasData, setHasData] = useState(false);
  const [scannedAt, setScannedAt] = useState(null);
  const [sentimentFilter, setSentimentFilter] = useState('');
  const [tab, setTab] = useState('posts');

  // Track whether we already loaded once so we can auto-reload when a background scan finishes
  const wasScanning = useRef(false);

  // ---- Load cached data (returns instantly) ----
  const loadData = useCallback(() => {
    Promise.all([
      fetchSentimentSummary(),
      fetchSentimentTimeseries(72),
      fetchSentimentPosts(sentimentFilter ? { sentiment: sentimentFilter } : undefined),
      fetchCrisisCheck(),
      fetchTrending(),
      fetchFraudAlerts(),
      fetchSecurityThreats(),
      fetchAISummary().catch(() => null),
    ])
      .then(([s, ts, p, c, t, fa, st, ai]) => {
        setSummary(s);
        setTimeseries(ts.map(t => ({
          ...t,
          time: new Date(t.timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
          positive: Math.round((t.positive_pct || 0) * 100),
          negative: Math.round((t.negative_pct || 0) * 100),
          neutral: Math.round((t.neutral_pct || 0) * 100),
        })).filter((_, i) => i % 2 === 0));
        setPosts(p);
        setCrisis(c);
        setTrending(t);
        setFraudAlerts(fa);
        setSecurityThreats(st);
        if (ai) setAiSummary(ai);
        if (s && s.total_posts_analyzed > 0) setHasData(true);
      })
      .catch(console.error);
  }, [sentimentFilter]);

  // ---- Poll scan status every 2 s ----
  useEffect(() => {
    let timer;
    function poll() {
      fetchScanStatus()
        .then(status => {
          setScanning(status.scanning);
          if (status.scanned_at) setScannedAt(status.scanned_at);
          if (status.has_data) setHasData(true);

          // When scan just finished, reload data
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

  // Load data on mount and when sentiment filter changes
  useEffect(() => { loadData(); }, [loadData]);

  async function handleRescan() {
    try {
      await rescanSentiment();
      // The backend returns immediately — scanning flag will be picked up by polling
    } catch (e) {
      console.error(e);
    }
  }

  const TrendIcon = summary?.sentiment_trend === 'up' ? TrendingUp :
                    summary?.sentiment_trend === 'down' ? TrendingDown : Minus;
  const trendColor = summary?.sentiment_trend === 'up' ? 'text-green-400' :
                     summary?.sentiment_trend === 'down' ? 'text-red-400' : 'text-gray-400';

  // Show a full-page loading state while the very first scan hasn't produced data yet
  if (!hasData && !summary) {
    return (
      <div className="p-4 sm:p-6 max-w-[1600px] mx-auto">
        <div className="flex items-center gap-3 mb-8">
          <div className="p-2 rounded-lg bg-green-500/20">
            <BarChart3 className="w-6 h-6 text-green-400" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-gray-800">AI-Powered Sentiment & Threat Monitoring</h1>
            <p className="text-sm text-gray-500">
              Live data from Reddit &amp; Google News — AI-powered fraud detection, threat assessment &amp; crisis analysis
            </p>
          </div>
        </div>
        <div className="flex flex-col items-center justify-center py-24">
          <div className="w-12 h-12 border-2 border-green-400 border-t-transparent rounded-full animate-spin mb-5" />
          <h2 className="text-lg font-bold text-gray-800 mb-2">Running Initial Scan</h2>
          <p className="text-sm text-gray-500 text-center max-w-md">
            {scanning
              ? 'Scraping Reddit & Google News, running AI analysis... This typically takes 2–5 minutes on the first load. Results will appear automatically.'
              : 'Waiting for background scan to start...'}
          </p>
          <div className="mt-6 flex items-center gap-2 px-4 py-2 rounded-lg bg-green-500/10 border border-green-500/20">
            <RefreshCw className="w-3.5 h-3.5 text-green-400 animate-spin" />
            <span className="text-xs text-green-500">Auto-refreshing every 2 seconds</span>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 sm:space-y-6 max-w-[1600px] mx-auto">
      {/* Scan-in-progress banner */}
      {scanning && (
        <div className="flex items-center gap-2 px-4 py-2 rounded-lg bg-blue-500/10 border border-blue-500/20">
          <div className="w-3.5 h-3.5 border-2 border-blue-400 border-t-transparent rounded-full animate-spin" />
          <span className="text-xs text-blue-500">
            Refreshing data in background — current results still visible...
          </span>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-green-500/20">
            <BarChart3 className="w-5 h-5 sm:w-6 sm:h-6 text-green-400" />
          </div>
          <div>
            <h1 className="text-base sm:text-xl font-bold text-gray-800">AI-Powered Sentiment & Threat Monitoring</h1>
            <p className="text-xs sm:text-sm text-gray-400 hidden sm:block">
              Live data from Reddit &amp; Google News — AI-powered fraud detection, threat assessment &amp; crisis analysis
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button
            onClick={handleRescan}
            disabled={scanning}
            className="flex items-center gap-2 px-4 py-2 rounded-lg bg-green-500/20 text-green-400 hover:bg-green-500/30 transition-colors disabled:opacity-50 text-sm font-medium"
          >
            <RefreshCw className={`w-4 h-4 ${scanning ? 'animate-spin' : ''}`} />
            {scanning ? 'Scanning...' : 'Rescan'}
          </button>
          {scannedAt && (
            <span className="text-[10px] text-gray-500">
              Updated {new Date(scannedAt).toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {/* Crisis Alert */}
      {crisis?.is_crisis && (
        <div className={`rounded-xl p-4 border ${
          crisis.severity === 'critical' ? 'bg-red-500/10 border-red-500/30' :
          crisis.severity === 'high' ? 'bg-orange-500/10 border-orange-500/30' :
          'bg-yellow-500/10 border-yellow-500/30'
        }`}>
          <div className="flex items-center gap-2 mb-2">
            <AlertTriangle className={`w-5 h-5 ${
              crisis.severity === 'critical' ? 'text-red-400' : 'text-yellow-400'
            }`} />
            <h3 className="text-sm font-bold text-gray-800">{crisis.alert?.title}</h3>
          </div>
          <p className="text-xs text-gray-600 mb-2">{crisis.alert?.description}</p>
          {crisis.alert?.sample_negative_posts?.length > 0 && (
            <div className="mt-2 mb-2">
              <p className="text-xs font-semibold text-gray-500 mb-1">Sample Posts:</p>
              {crisis.alert.sample_negative_posts.slice(0, 3).map((t, i) => (
                <p key={i} className="text-xs text-red-500 ml-2">• {t}</p>
              ))}
            </div>
          )}
          {crisis.alert?.recommended_actions && (
            <div className="mt-2">
              <p className="text-xs font-semibold text-gray-500 mb-1">Recommended Actions:</p>
              <ul className="grid grid-cols-2 gap-1">
                {crisis.alert.recommended_actions.map((action, i) => (
                  <li key={i} className="text-xs text-gray-600 flex items-center gap-1">
                    <span className="w-1 h-1 rounded-full bg-yellow-400 shrink-0" />
                    {action}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Fraud Alert Banner */}
      {fraudAlerts.length > 0 && (
        <div className="rounded-xl p-4 border bg-red-500/10 border-red-500/20">
          <div className="flex items-center gap-2 mb-1">
            <ShieldAlert className="w-5 h-5 text-red-400" />
            <h3 className="text-sm font-bold text-red-500">
              {fraudAlerts.length} Potential Fraud Campaign{fraudAlerts.length !== 1 ? 's' : ''} Detected
            </h3>
          </div>
          <p className="text-xs text-gray-500">
            Posts matching fraud patterns (fake giveaways, phishing, impersonation) were found.
            Review them in the Fraud Alerts tab below.
          </p>
        </div>
      )}

      {/* Security Threat Banner */}
      {securityThreats.length > 0 && (
        <div className={`rounded-xl p-4 border ${
          securityThreats.some(t => t.security_threat?.threat_level === 'critical')
            ? 'bg-red-600/15 border-red-600/40 ring-1 ring-red-500/30'
            : 'bg-orange-500/10 border-orange-500/20'
        }`}>
          <div className="flex items-center gap-2 mb-1">
            <Siren className={`w-5 h-5 ${
              securityThreats.some(t => t.security_threat?.threat_level === 'critical')
                ? 'text-red-400 animate-pulse' : 'text-orange-400'
            }`} />
            <h3 className="text-sm font-bold text-red-500">
              ⚠ {securityThreats.length} Physical Security Threat{securityThreats.length !== 1 ? 's' : ''} Detected
            </h3>
          </div>
          <p className="text-xs text-gray-600">
            Posts containing language indicating potential physical security risks to Coca-Cola employees,
            offices, or events. Immediate review recommended.
          </p>
        </div>
      )}

      {/* AI Risk Assessment */}
      {aiSummary?.executive_summary && (
        <div className="rounded-xl border bg-gradient-to-r from-purple-500/[0.08] via-blue-500/[0.06] to-cyan-500/[0.08] border-purple-500/20 p-5">
          <div className="flex items-center gap-2 mb-3">
            <div className="p-1.5 rounded-lg bg-purple-500/20">
              <Brain className="w-4 h-4 text-purple-400" />
            </div>
            <h3 className="text-sm font-bold text-gray-800">AI Risk Assessment</h3>
            <span className="ml-auto flex items-center gap-1 px-2 py-0.5 rounded-full bg-purple-500/15 text-[10px] text-purple-500 font-medium">
              <Sparkles className="w-3 h-3" /> GPT-4o-mini + Embeddings
            </span>
            {aiSummary.overall_risk_level && (
              <span className={`px-2 py-0.5 rounded text-[10px] font-bold uppercase ${
                aiSummary.overall_risk_level === 'critical' ? 'bg-red-600/30 text-red-500' :
                aiSummary.overall_risk_level === 'high' ? 'bg-orange-500/30 text-orange-500' :
                aiSummary.overall_risk_level === 'medium' ? 'bg-yellow-500/20 text-yellow-600' :
                'bg-green-500/20 text-green-600'
              }`}>
                {aiSummary.overall_risk_level} risk
              </span>
            )}
          </div>

          <p className="text-sm text-gray-700 mb-3 leading-relaxed">{aiSummary.executive_summary}</p>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-3">
            {aiSummary.threat_assessment && (
              <div className="bg-gray-50 rounded-lg p-3">
                <h4 className="text-[10px] font-bold text-red-400 uppercase tracking-wide mb-1">Threat Assessment</h4>
                <p className="text-xs text-gray-600 leading-relaxed">{aiSummary.threat_assessment}</p>
              </div>
            )}
            {aiSummary.fraud_assessment && (
              <div className="bg-gray-50 rounded-lg p-3">
                <h4 className="text-[10px] font-bold text-orange-400 uppercase tracking-wide mb-1">Fraud Assessment</h4>
                <p className="text-xs text-gray-600 leading-relaxed">{aiSummary.fraud_assessment}</p>
              </div>
            )}
            {aiSummary.brand_health && (
              <div className="bg-gray-50 rounded-lg p-3">
                <h4 className="text-[10px] font-bold text-green-400 uppercase tracking-wide mb-1">Brand Health</h4>
                <p className="text-xs text-gray-600 leading-relaxed">{aiSummary.brand_health}</p>
              </div>
            )}
          </div>

          {aiSummary.key_findings?.length > 0 && (
            <div className="mb-3">
              <h4 className="text-[10px] font-bold text-purple-400 uppercase tracking-wide mb-1.5">Key Findings</h4>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-1.5">
                {aiSummary.key_findings.map((f, i) => (
                  <div key={i} className="flex items-start gap-1.5 text-xs text-gray-600">
                    <Target className="w-3 h-3 text-purple-400 mt-0.5 shrink-0" />
                    <span>{f}</span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {aiSummary.recommended_actions?.length > 0 && (
              <div>
                <h4 className="text-[10px] font-bold text-cyan-400 uppercase tracking-wide mb-1.5">Recommended Actions</h4>
                {aiSummary.recommended_actions.map((a, i) => (
                  <div key={i} className="flex items-start gap-1.5 text-xs text-gray-600 mb-1">
                    <Activity className="w-3 h-3 text-cyan-400 mt-0.5 shrink-0" />
                    <span>{a}</span>
                  </div>
                ))}
              </div>
            )}
            {aiSummary.watch_items?.length > 0 && (
              <div>
                <h4 className="text-[10px] font-bold text-yellow-400 uppercase tracking-wide mb-1.5">Watch Items</h4>
                {aiSummary.watch_items.map((w, i) => (
                  <div key={i} className="flex items-start gap-1.5 text-xs text-gray-600 mb-1">
                    <AlertTriangle className="w-3 h-3 text-yellow-400 mt-0.5 shrink-0" />
                    <span>{w}</span>
                  </div>
                ))}
              </div>
            )}
          </div>

          <p className="text-[10px] text-gray-400 mt-3">
            Analysed {aiSummary.posts_analyzed ?? '—'} posts with OpenAI embeddings + GPT-4o-mini classification
          </p>
        </div>
      )}

      {/* Stats */}
      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-8 gap-2 sm:gap-3">
          <StatCard label="Total Posts" value={formatNumber(summary.total_posts_analyzed)} color="text-blue-400" />
          <StatCard
            label="Positive"
            value={`${summary.current_positive_pct}%`}
            color="text-green-400"
            icon={ThumbsUp}
          />
          <StatCard
            label="Negative"
            value={`${summary.breakdown ? Math.round(summary.breakdown.negative / Math.max(summary.total_posts_analyzed, 1) * 100) : 0}%`}
            color="text-red-400"
            icon={ThumbsDown}
          />
          <StatCard label="Reddit Posts" value={summary.platforms?.Reddit ?? 0} color="text-orange-400" />
          <StatCard label="News Articles" value={summary.platforms?.News ?? 0} color="text-purple-400" />
          <StatCard label="Fraud Alerts" value={summary.fraud_alerts ?? 0} color="text-red-400" icon={ShieldAlert} />
          <StatCard label="Security Threats" value={summary.security_threats ?? 0} color={summary.security_critical > 0 ? 'text-red-500' : 'text-orange-400'} icon={Siren} />
          <StatCard label="Crisis Posts" value={summary.crisis_indicators ?? 0} color="text-yellow-400" />
          <StatCard label="Engagement" value={formatNumber(summary.total_engagement)} color="text-cyan-400" />
        </div>
      )}

      {/* Sentiment Chart */}
      <div className="glass-card rounded-xl p-5">
        <h3 className="text-sm font-semibold text-gray-800 mb-4">Sentiment Over Time (72h)</h3>
        <div className="h-64">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={timeseries}>
              <defs>
                <linearGradient id="gPos" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#22c55e" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#22c55e" stopOpacity={0} />
                </linearGradient>
                <linearGradient id="gNeg" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#ef4444" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#ef4444" stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="time" tick={{ fill: '#94a3b8', fontSize: 10 }} axisLine={false} tickLine={false} interval="preserveStartEnd" />
              <YAxis domain={[0, 100]} tick={{ fill: '#94a3b8', fontSize: 10 }} axisLine={false} tickLine={false} width={30} />
              <Tooltip contentStyle={{ backgroundColor: '#ffffff', border: '1px solid #C8DEF5', borderRadius: 8, fontSize: 12, color: '#334155' }} />
              <Area type="monotone" dataKey="positive" stroke="#22c55e" fill="url(#gPos)" strokeWidth={2} name="Positive %" />
              <Area type="monotone" dataKey="negative" stroke="#ef4444" fill="url(#gNeg)" strokeWidth={2} name="Negative %" />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Tabs: Posts / Fraud Alerts / Security / Crisis */}
      <div className="flex gap-1.5 sm:gap-2 border-b border-coke-border/30 pb-2 overflow-x-auto">
        {[
          { key: 'posts', label: 'All Posts', icon: MessageCircle },
          { key: 'fraud', label: `Fraud Alerts (${fraudAlerts.length})`, icon: ShieldAlert },
          { key: 'security', label: `Security Threats (${securityThreats.length})`, icon: Siren },
          { key: 'crisis', label: 'Crisis Monitor', icon: AlertTriangle },
        ].map(({ key, label, icon: Icon }) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`flex items-center gap-1 sm:gap-1.5 px-2 sm:px-3 py-2 rounded-t text-[10px] sm:text-xs font-medium transition-colors whitespace-nowrap ${
              tab === key ? 'bg-coke-sky/15 text-gray-800' : 'text-gray-500 hover:text-gray-700'
            }`}
          >
            <Icon className="w-3.5 h-3.5" />
            {label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-3 sm:gap-4">
        {/* Main Content (left 2/3) */}
        <div className="lg:col-span-2 glass-card rounded-xl p-3 sm:p-5">
          {tab === 'posts' && (
            <>
              <div className="flex items-center justify-between mb-4">
                <h3 className="text-sm font-semibold text-gray-800">Social Media Posts</h3>
                <div className="flex gap-1.5">
                  {['', 'positive', 'negative', 'neutral'].map(s => (
                    <button
                      key={s}
                      onClick={() => setSentimentFilter(s)}
                      className={`px-2 py-1 rounded text-xs font-medium transition-colors ${
                        sentimentFilter === s ? 'bg-coke-sky/15 text-gray-800' : 'text-gray-500 hover:text-gray-700'
                      }`}
                    >
                      {s || 'All'}
                    </button>
                  ))}
                </div>
              </div>
              <div className="space-y-2 max-h-[500px] overflow-y-auto pr-2">
                {posts.map((post) => (
                  <div key={post.id} className="bg-gray-50 rounded-lg p-3 hover:bg-gray-100 transition-colors">
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex-1 min-w-0">
                        <div className="flex items-center gap-2 mb-1 flex-wrap">
                          <span className="text-xs font-medium text-gray-600">{post.author}</span>
                          <span className="text-xs text-gray-400">·</span>
                          <span className="text-xs text-gray-500">{post.platform}</span>
                          {post.subreddit && (
                            <span className="text-xs text-orange-400">{post.subreddit}</span>
                          )}
                          <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${getSentimentBg(post.sentiment)}`}>
                            {post.sentiment}
                          </span>
                          {post.is_fraud_risk && (
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-red-500/20 text-red-500">
                              FRAUD RISK
                            </span>
                          )}
                          {post.ai_analysis?.ai_powered && (
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-purple-500/15 text-purple-500 flex items-center gap-0.5">
                              <Sparkles className="w-2.5 h-2.5" /> AI
                            </span>
                          )}
                        </div>
                        <a
                          href={post.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-sm text-gray-700 leading-relaxed hover:text-blue-500 transition-colors"
                        >
                          {post.text}
                          <ExternalLink className="w-3 h-3 inline ml-1 opacity-40" />
                        </a>
                        {post.body && (
                          <p className="text-xs text-gray-500 mt-1 line-clamp-2">{post.body}</p>
                        )}
                        <div className="flex items-center gap-3 mt-2 flex-wrap">
                          {post.engagement > 0 && (
                            <span className="text-xs text-gray-500">
                              {formatNumber(post.engagement)} engagement
                            </span>
                          )}
                          {post.match_context && (
                            <span className="text-xs text-gray-600">{post.match_context}</span>
                          )}
                          {post.topics?.length > 0 && (
                            <div className="flex gap-1 flex-wrap">
                              {post.topics.slice(0, 4).map(t => (
                                <span key={t} className="text-[10px] text-gray-500">#{t}</span>
                              ))}
                            </div>
                          )}
                        </div>
                        {post.ai_analysis?.sentiment_reasoning && (
                          <p className="text-[10px] text-purple-500/70 mt-1.5 flex items-start gap-1">
                            <Brain className="w-3 h-3 shrink-0 mt-px" />
                            <span>
                              {post.ai_analysis.sentiment_reasoning}
                              {post.ai_analysis.threat_similarity > 0.3 && (
                                <span className="text-red-500 ml-1">
                                  · Threat sim: {Math.round(post.ai_analysis.threat_similarity * 100)}%
                                </span>
                              )}
                              {post.ai_analysis.fraud_similarity > 0.3 && (
                                <span className="text-orange-500 ml-1">
                                  · Fraud sim: {Math.round(post.ai_analysis.fraud_similarity * 100)}%
                                </span>
                              )}
                            </span>
                          </p>
                        )}
                      </div>
                      <div className="text-right shrink-0">
                        <p className="text-xs text-gray-500">{Math.round(post.confidence * 100)}%</p>
                        {post.ai_analysis?.ai_powered && (
                          <p className="text-[10px] text-purple-400 mt-0.5">AI</p>
                        )}
                      </div>
                    </div>
                  </div>
                ))}
                {posts.length === 0 && (
                  <p className="text-sm text-gray-500 text-center py-8">No posts found. Try rescanning.</p>
                )}
              </div>
            </>
          )}

          {tab === 'fraud' && (
            <>
              <div className="flex items-center gap-2 mb-4">
                <ShieldAlert className="w-4 h-4 text-red-400" />
                <h3 className="text-sm font-semibold text-gray-800">Fraud Campaign Alerts</h3>
              </div>
              <p className="text-xs text-gray-500 mb-4">
                Posts matching fraud patterns — fake giveaways, phishing links, impersonation of the Coca-Cola brand, and urgency tactics designed to mislead consumers.
              </p>
              <div className="space-y-3 max-h-[500px] overflow-y-auto pr-2">
                {fraudAlerts.map((alert) => (
                  <div key={alert.id} className="bg-red-500/[0.05] border border-red-500/20 rounded-lg p-4">
                    <div className="flex items-center gap-2 mb-2 flex-wrap">
                      <span className="text-xs font-medium text-gray-600">{alert.author}</span>
                      <span className="text-xs text-gray-400">·</span>
                      <span className="text-xs text-gray-500">{alert.platform}</span>
                      {alert.subreddit && (
                        <span className="text-xs text-orange-400">{alert.subreddit}</span>
                      )}
                      <span className="px-1.5 py-0.5 rounded text-[10px] font-medium bg-red-500/20 text-red-500">
                        FRAUD RISK
                      </span>
                      {alert.ai_analysis?.fraud_risk && alert.ai_analysis.fraud_risk !== 'none' && (
                        <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium flex items-center gap-0.5 ${
                          alert.ai_analysis.fraud_risk === 'high' ? 'bg-red-600/20 text-red-500' :
                          'bg-orange-500/15 text-orange-500'
                        }`}>
                          <Sparkles className="w-2.5 h-2.5" /> AI: {alert.ai_analysis.fraud_risk}
                        </span>
                      )}
                    </div>
                    <a
                      href={alert.url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sm text-gray-700 font-medium hover:text-red-500 transition-colors block mb-2"
                    >
                      {alert.text}
                      <ExternalLink className="w-3 h-3 inline ml-1 opacity-40" />
                    </a>
                    {alert.body && (
                      <p className="text-xs text-gray-500 mb-2 line-clamp-3">{alert.body}</p>
                    )}
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {alert.fraud_signals?.map((signal, i) => (
                        <span key={i} className="px-2 py-0.5 rounded bg-red-500/10 text-[10px] text-red-500 border border-red-500/20">
                          {signal}
                        </span>
                      ))}
                    </div>
                    {alert.crisis_topics?.length > 0 && (
                      <div className="flex flex-wrap gap-1 mt-2">
                        {alert.crisis_topics.map((t, i) => (
                          <span key={i} className="text-[10px] text-yellow-400 bg-yellow-500/10 px-1.5 py-0.5 rounded">
                            {t}
                          </span>
                        ))}
                      </div>
                    )}
                    {alert.ai_analysis?.fraud_reasoning && (
                      <p className="text-[10px] text-purple-500/70 mt-2 flex items-start gap-1">
                        <Brain className="w-3 h-3 shrink-0 mt-px" />
                        <span>
                          {alert.ai_analysis.fraud_reasoning}
                          {alert.ai_analysis.fraud_similarity > 0.3 && (
                            <span className="text-orange-500 ml-1">
                              · Vector match: {Math.round(alert.ai_analysis.fraud_similarity * 100)}%
                            </span>
                          )}
                        </span>
                      </p>
                    )}
                  </div>
                ))}
                {fraudAlerts.length === 0 && (
                  <div className="text-center py-8">
                    <ShieldAlert className="w-8 h-8 text-green-400 mx-auto mb-2 opacity-50" />
                    <p className="text-sm text-gray-500">No fraud campaigns detected. Consumer protection is active.</p>
                  </div>
                )}
              </div>
            </>
          )}

          {tab === 'security' && (
            <>
              <div className="flex items-center gap-2 mb-4">
                <Siren className="w-4 h-4 text-red-400" />
                <h3 className="text-sm font-semibold text-gray-800">Physical Security Threat Detection</h3>
              </div>
              <p className="text-xs text-gray-500 mb-4">
                Posts flagged for language indicating potential physical security risks — threats of violence
                against Coca-Cola offices, employees, events, or facilities. Posts are scored by severity
                based on direct threats, weapon mentions, target specificity, and planning language.
              </p>
              <div className="space-y-3 max-h-[500px] overflow-y-auto pr-2">
                {securityThreats.map((threat) => {
                  const t = threat.security_threat || {};
                  const levelColor = t.threat_level === 'critical' ? 'red' :
                                     t.threat_level === 'high' ? 'orange' : 'yellow';
                  return (
                    <div key={threat.id} className={`bg-${levelColor}-500/[0.06] border border-${levelColor}-500/25 rounded-lg p-4 ${
                      t.threat_level === 'critical' ? 'ring-1 ring-red-500/30' : ''
                    }`}>
                      <div className="flex items-center justify-between mb-2">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-xs font-medium text-gray-600">{threat.author}</span>
                          <span className="text-xs text-gray-400">·</span>
                          <span className="text-xs text-gray-500">{threat.platform}</span>
                          {threat.subreddit && (
                            <span className="text-xs text-orange-400">{threat.subreddit}</span>
                          )}
                          <span className={`px-1.5 py-0.5 rounded text-[10px] font-bold uppercase ${
                            t.threat_level === 'critical' ? 'bg-red-600/30 text-red-500 animate-pulse' :
                            t.threat_level === 'high' ? 'bg-orange-500/30 text-orange-500' :
                            'bg-yellow-500/20 text-yellow-600'
                          }`}>
                            {t.threat_level} THREAT
                          </span>
                        </div>
                        <div className="text-right">
                          <span className={`text-xs font-bold ${
                            t.threat_score >= 60 ? 'text-red-400' :
                            t.threat_score >= 35 ? 'text-orange-400' : 'text-yellow-400'
                          }`}>
                            Score: {t.threat_score}/100
                          </span>
                        </div>
                      </div>

                      <a
                        href={threat.url}
                        target="_blank"
                        rel="noopener noreferrer"
                      className="text-sm text-gray-700 font-medium hover:text-red-500 transition-colors block mb-2"
                    >
                      {threat.text}
                      <ExternalLink className="w-3 h-3 inline ml-1 opacity-40" />
                    </a>
                      {threat.body && (
                        <p className="text-xs text-gray-500 mb-2 line-clamp-3">{threat.body}</p>
                      )}

                      {t.matched_categories?.length > 0 && (
                        <div className="flex flex-wrap gap-1.5 mt-2">
                          {t.matched_categories.map((cat, i) => (
                            <span key={i} className={`px-2 py-0.5 rounded text-[10px] font-medium border ${
                              cat === 'direct_violence_threat' ? 'bg-red-600/20 text-red-500 border-red-500/30' :
                              cat === 'weapon_mention' ? 'bg-red-500/15 text-red-500 border-red-500/25' :
                              cat === 'mass_casualty_reference' ? 'bg-red-600/20 text-red-500 border-red-500/30' :
                              cat === 'self_harm_intent' ? 'bg-pink-500/15 text-pink-500 border-pink-500/25' :
                              cat === 'target_mention' ? 'bg-orange-500/15 text-orange-500 border-orange-500/25' :
                              'bg-yellow-500/15 text-yellow-600 border-yellow-500/25'
                            }`}>
                              {cat.replace(/_/g, ' ')}
                            </span>
                          ))}
                        </div>
                      )}

                      {t.matched_snippets?.length > 0 && (
                        <div className="mt-2 space-y-1">
                          <p className="text-[10px] text-gray-500 uppercase tracking-wide">Matched Indicators:</p>
                          {t.matched_snippets.map((snippet, i) => (
                            <p key={i} className="text-xs text-red-500/80 bg-red-500/10 px-2 py-1 rounded font-mono">
                              "{snippet}"
                            </p>
                          ))}
                        </div>
                      )}

                      <div className="mt-3 pt-2 border-t border-gray-200 flex items-center gap-2 text-[10px] text-gray-500 flex-wrap">
                        <span>Posted: {new Date(threat.created_at).toLocaleString()}</span>
                        {threat.engagement > 0 && <span>· {threat.engagement} engagement</span>}
                        {t.vector_similarity > 0 && (
                          <span className="text-red-500">
                            · Vector similarity: {Math.round(t.vector_similarity * 100)}%
                            {t.similar_category && ` (${t.similar_category.replace(/_/g, ' ')})`}
                          </span>
                        )}
                      </div>
                      {(threat.ai_analysis?.threat_reasoning || t.ai_reasoning) && (
                        <p className="text-[10px] text-purple-500/70 mt-2 flex items-start gap-1">
                          <Brain className="w-3 h-3 shrink-0 mt-px" />
                          <span>AI: {threat.ai_analysis?.threat_reasoning || t.ai_reasoning}</span>
                        </p>
                      )}
                    </div>
                  );
                })}
                {securityThreats.length === 0 && (
                  <div className="text-center py-8">
                    <Siren className="w-8 h-8 text-green-400 mx-auto mb-2 opacity-50" />
                    <p className="text-sm text-green-400 font-medium">No physical security threats detected</p>
                    <p className="text-xs text-gray-500 mt-1">
                      Monitoring {summary?.total_posts_analyzed ?? 0} posts for violence threats,
                      weapon mentions, and targeting of Coca-Cola personnel/facilities.
                    </p>
                  </div>
                )}
              </div>
            </>
          )}

          {tab === 'crisis' && (
            <>
              <div className="flex items-center gap-2 mb-4">
                <AlertTriangle className="w-4 h-4 text-yellow-400" />
                <h3 className="text-sm font-semibold text-gray-800">Crisis & PR Monitor</h3>
              </div>
              <p className="text-xs text-gray-500 mb-4">
                Monitoring for PR crises related to sponsorships, boycotts, health/safety concerns, legal issues, and brand reputation threats.
              </p>
              {crisis?.is_crisis ? (
                <div className="space-y-3">
                  <div className={`rounded-lg p-4 border ${
                    crisis.severity === 'critical' ? 'bg-red-500/10 border-red-500/30' :
                    crisis.severity === 'high' ? 'bg-orange-500/10 border-orange-500/30' :
                    'bg-yellow-500/10 border-yellow-500/30'
                  }`}>
                    <p className="text-sm text-gray-800 font-medium mb-1">{crisis.alert?.title}</p>
                    <p className="text-xs text-gray-600">{crisis.alert?.description}</p>
                  </div>
                  {crisis.crisis_categories && (
                    <div>
                      <p className="text-xs font-semibold text-gray-500 mb-2">Crisis Categories:</p>
                      <div className="flex flex-wrap gap-2">
                        {Object.entries(crisis.crisis_categories).map(([cat, count]) => (
                          <span key={cat} className="px-2 py-1 rounded bg-yellow-500/10 text-xs text-yellow-600 border border-yellow-500/20">
                            {cat.replace(/_/g, ' ')} ({count})
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ) : (
                <div className="text-center py-8">
                  <AlertTriangle className="w-8 h-8 text-green-400 mx-auto mb-2 opacity-50" />
                  <p className="text-sm text-green-400 font-medium">No active PR crisis detected</p>
                  <p className="text-xs text-gray-500 mt-1">
                    Positive sentiment at {crisis?.current_positive_pct ?? '—'}%.
                    Monitoring {summary?.total_posts_analyzed ?? 0} posts.
                  </p>
                </div>
              )}
            </>
          )}
        </div>

        {/* Sidebar: Trending Topics */}
        <div className="glass-card rounded-xl p-5">
          <div className="flex items-center gap-2 mb-4">
            <Hash className="w-4 h-4 text-purple-400" />
            <h3 className="text-sm font-semibold text-gray-800">Trending Topics</h3>
          </div>
          <div className="space-y-2">
            {trending.map((topic, i) => (
              <div key={i} className="flex items-center justify-between py-2 border-b border-coke-border/30 last:border-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs text-gray-500 w-4">{i + 1}</span>
                  <span className="text-sm text-gray-800 font-medium">{topic.topic}</span>
                </div>
                <div className="flex items-center gap-2">
                  <span className={`text-xs ${getSentimentColor(topic.sentiment)}`}>
                    {formatNumber(topic.volume)}
                  </span>
                </div>
              </div>
            ))}
            {trending.length === 0 && (
              <p className="text-xs text-gray-500 text-center py-4">No trends yet. Run a scan first.</p>
            )}
          </div>

          {/* Platform Breakdown */}
          {summary?.platforms && (
            <div className="mt-6 pt-4 border-t border-coke-border/30">
              <h4 className="text-xs font-semibold text-gray-500 mb-3">Sources</h4>
              <div className="grid grid-cols-2 gap-2">
                {Object.entries(summary.platforms).map(([platform, count]) => (
                  <div key={platform} className="bg-gray-100 rounded-lg p-3 text-center">
                    <p className="text-lg font-bold text-gray-800">{count}</p>
                    <p className="text-xs text-gray-500">{platform}</p>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
