import { useState, useEffect, useRef, useCallback } from 'react';
import {
  ShieldAlert, Search, Filter, FileDown,
  ExternalLink, AlertTriangle, ChevronDown, ChevronUp, Eye
} from 'lucide-react';
import { fetchCounterfeitListings, fetchCounterfeitSummary, generateTakedown, rescanMarketplaces, scanMarketplace, fetchCounterfeitScanStatus, clearCounterfeitCache, streamScanMarketplace } from '../api/client';
import StatCard from '../components/StatCard';
import RiskBadge, { StatusBadge } from '../components/Badges';
import { formatCurrency, getRiskColor, getRiskBgColor, timeAgo } from '../utils/helpers';

export default function CounterfeitDetection() {
  const [listings, setListings] = useState([]);
  const [summary, setSummary] = useState(null);
  const [scanning, setScanning] = useState(false);
  const [hasData, setHasData] = useState(false);
  const [scannedAt, setScannedAt] = useState(null);
  const [filter, setFilter] = useState({ status: '', marketplace: '' });
  const [expandedId, setExpandedId] = useState(null);
  const [takedownResult, setTakedownResult] = useState(null);
  const [searchQuery, setSearchQuery] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [searchScanning, setSearchScanning] = useState(false);

  const wasScanning = useRef(false);
  const abortStreamRef = useRef(null);

  // Build summary object from a results array
  const buildSummary = (results) => {
    const high = results.filter(l => l.risk_score >= 80).length;
    const med = results.filter(l => l.risk_score >= 50 && l.risk_score < 80).length;
    const low = results.filter(l => l.risk_score < 50).length;
    const byMp = {};
    results.forEach(l => { byMp[l.marketplace] = (byMp[l.marketplace] || 0) + 1; });
    return {
      total_flagged: results.length,
      high_risk: high, medium_risk: med, low_risk: low,
      takedowns_sent: results.filter(l => l.status === 'takedown_sent').length,
      removed: results.filter(l => l.status === 'removed').length,
      by_marketplace: byMp,
      avg_risk_score: results.length ? Math.round(results.reduce((s, l) => s + l.risk_score, 0) / results.length * 10) / 10 : 0,
      total_value_at_risk: results.reduce((s, l) => s + l.price, 0),
    };
  };

  const loadData = useCallback((bustCache = false) => {
    if (bustCache) clearCounterfeitCache();
    Promise.all([
      fetchCounterfeitListings(filter.status || filter.marketplace ? filter : undefined),
      fetchCounterfeitSummary(),
    ])
      .then(([l, s]) => {
        setListings(l);
        setSummary(s);
        if (s && s.total_flagged > 0) setHasData(true);
      })
      .catch(console.error);
  }, [filter]);

  // Poll scan status every 2s
  useEffect(() => {
    let timer;
    function poll() {
      fetchCounterfeitScanStatus()
        .then(status => {
          setScanning(status.scanning);
          if (status.scanned_at) setScannedAt(status.scanned_at);
          if (status.has_data) setHasData(true);
          if (wasScanning.current && !status.scanning) {
            loadData(true);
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

  // Cleanup stream on unmount
  useEffect(() => {
    return () => { if (abortStreamRef.current) abortStreamRef.current(); };
  }, []);

  const handleRescan = async () => {
    try {
      if (abortStreamRef.current) abortStreamRef.current();
      setScanning(true);
      wasScanning.current = true;
      await rescanMarketplaces();
      setSearchQuery('');
      setSearchInput('');
    } catch (e) {
      console.error(e);
    }
  };

  const handleScanAll = () => {
    if (abortStreamRef.current) abortStreamRef.current();
    setSearchScanning(false);
    setSearchQuery('');
    setSearchInput('');
    loadData(true);
  };

  // Streaming scan — shows cached results immediately, then appends live results
  const startStreamingScan = (query) => {
    // Abort any previous stream
    if (abortStreamRef.current) abortStreamRef.current();

    setSearchScanning(true);
    let accumulated = [];

    const abort = streamScanMarketplace(query, {
      onResults: (items, phase) => {
        if (phase === 'cached') {
          // Replace with cached results (instant)
          accumulated = [...items];
        } else {
          // Append live results
          accumulated = [...accumulated, ...items];
        }
        // Sort by risk score descending
        accumulated.sort((a, b) => b.risk_score - a.risk_score);
        setListings(accumulated);
        setSummary(buildSummary(accumulated));
      },
      onDone: () => {
        setSearchScanning(false);
        abortStreamRef.current = null;
      },
      onError: (err) => {
        console.error('Scan stream error:', err);
        setSearchScanning(false);
        abortStreamRef.current = null;
      },
    });
    abortStreamRef.current = abort;
  };

  const handleSearch = async (e) => {
    e.preventDefault();
    const q = searchInput.trim();
    if (!q) {
      setSearchQuery('');
      loadData();
      return;
    }
    setSearchQuery(q);
    startStreamingScan(q);
  };

  const handleCategoryClick = (category) => {
    setSearchInput(category);
    setSearchQuery(category);
    startStreamingScan(category);
  };

  // Client-side filter on top of loaded listings
  const filteredListings = listings;

  const handleTakedown = async (id) => {
    try {
      const result = await generateTakedown(id);
      setTakedownResult(result);
    } catch (e) {
      console.error(e);
    }
  };

  if (!hasData && scanning) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-3">
        <div className="w-8 h-8 border-2 border-red-400 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm text-gray-500">Initial scan running — scraping eBay & Amazon…</p>
        <p className="text-xs text-gray-400">Results appear automatically when ready.</p>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 sm:space-y-6 max-w-[1600px] mx-auto">
      {/* Scan-in-progress banner */}
      {scanning && hasData && (
        <div className="flex items-center gap-2 px-4 py-2 rounded-lg bg-red-500/10 border border-red-500/20">
          <div className="w-3.5 h-3.5 border-2 border-red-400 border-t-transparent rounded-full animate-spin" />
          <span className="text-xs text-red-500">Refreshing marketplace data in background — current results still visible…</span>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-red-500/20">
            <ShieldAlert className="w-5 h-5 sm:w-6 sm:h-6 text-red-400" />
          </div>
          <div>
            <h1 className="text-lg sm:text-xl font-bold text-gray-800">Counterfeit Merchandise Detection</h1>
            <p className="text-xs sm:text-sm text-gray-500 hidden sm:block">Scrapes Coca-Cola Store products, then searches eBay & Amazon for counterfeits</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button onClick={handleRescan} disabled={scanning}
            className="flex items-center gap-2 px-3 py-1.5 bg-red-500/20 hover:bg-red-500/30 text-red-400 rounded-lg text-xs sm:text-sm font-medium disabled:opacity-50">
            {scanning ? <div className="w-3.5 h-3.5 border-2 border-red-400 border-t-transparent rounded-full animate-spin" /> : <ShieldAlert className="w-3.5 h-3.5" />}
            {scanning ? 'Scanning…' : 'Rescan Marketplaces'}
          </button>
          {scannedAt && (
            <span className="text-[10px] text-gray-500">
              Updated {new Date(scannedAt).toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {/* Stats */}
      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-2 sm:gap-3">
          <StatCard label="Total Flagged" value={summary.total_flagged} color="text-red-400" />
          <StatCard label="High Risk" value={summary.high_risk} color="text-orange-400" />
          <StatCard label="Takedowns Sent" value={summary.takedowns_sent} color="text-yellow-400" />
          <StatCard label="Removed" value={summary.removed} color="text-green-400" />
          <StatCard label="Avg Risk Score" value={summary.avg_risk_score} color="text-red-400" />
          <StatCard label="Value at Risk" value={formatCurrency(summary.total_value_at_risk)} color="text-coke-gold" />
        </div>
      )}

      {/* Search & Filters */}
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <form onSubmit={handleSearch} className="flex items-center gap-2 bg-coke-card rounded-lg px-3 py-2 border border-coke-border flex-1 min-w-0 sm:min-w-[260px] sm:max-w-lg">
            <Search className="w-4 h-4 text-gray-400 shrink-0" />
            <input
              type="text"
              placeholder='Search Coca-Cola sub-category (e.g. "shirts", "bottles", "world cup")'
              value={searchInput}
              onChange={e => setSearchInput(e.target.value)}
              className="bg-transparent text-sm text-gray-700 outline-none w-full placeholder-gray-400"
            />
            {searchInput && (
              <button type="button" onClick={() => { setSearchInput(''); setSearchQuery(''); loadData(); }} className="text-gray-400 hover:text-gray-600 text-xs shrink-0">✕</button>
            )}
            <button type="submit" disabled={searchScanning} className="text-xs font-medium bg-coke-red hover:bg-red-600 text-white px-3 py-1 rounded shrink-0 disabled:opacity-50">
              {searchScanning ? 'Scanning...' : 'Scan'}
            </button>
          </form>
          <button
            onClick={handleScanAll}
            disabled={scanning}
            className="flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg bg-coke-red hover:bg-red-600 text-white disabled:opacity-50"
          >
            <Search className={`w-4 h-4 ${scanning ? 'animate-spin' : ''}`} />
            {scanning ? 'Scanning...' : 'Scan All'}
          </button>
        </div>
        {/* Quick category chips */}
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-gray-500">Quick scan:</span>
          {['World Cup', 'Shirts', 'Hoodie', 'Jacket', 'Hats', 'Bottles', 'Mugs', 'Signs', 'Posters', 'Collectibles', 'Vintage', 'Stickers', 'Bags', 'Toys', 'Cooler', 'Keychain', 'Phone Case', 'Coaster'].map(cat => (
            <button
              key={cat}
              onClick={() => handleCategoryClick(cat)}
              disabled={scanning}
              className={`px-3 py-1 text-xs rounded-full border transition-colors disabled:opacity-50 ${
                searchQuery.toLowerCase() === cat.toLowerCase()
                  ? 'bg-coke-red/20 text-red-500 border-red-400/50'
                  : 'bg-coke-card text-gray-500 border-coke-border hover:border-red-400/40 hover:text-gray-700'
              }`}
            >
              {cat}
            </button>
          ))}
        </div>
        {/* Status & marketplace filters */}
        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          <div className="flex items-center gap-2 bg-coke-card rounded-lg px-3 py-2 border border-coke-border">
          <Filter className="w-4 h-4 text-gray-400" />
          <select
            className="bg-transparent text-xs sm:text-sm text-gray-600 outline-none"
            value={filter.status}
            onChange={e => setFilter(f => ({ ...f, status: e.target.value }))}
          >
            <option value="">All Statuses</option>
            <option value="flagged">Flagged</option>
            <option value="reviewed">Reviewed</option>
            <option value="low_risk">Low Risk</option>
            <option value="takedown_sent">Takedown Sent</option>
            <option value="removed">Removed</option>
          </select>
        </div>
        <div className="flex items-center gap-2 bg-coke-card rounded-lg px-3 py-2 border border-coke-border">
          <Search className="w-4 h-4 text-gray-400" />
          <select
            className="bg-transparent text-xs sm:text-sm text-gray-600 outline-none"
            value={filter.marketplace}
            onChange={e => setFilter(f => ({ ...f, marketplace: e.target.value }))}
          >
            <option value="">All Marketplaces</option>
            <option value="eBay">eBay</option>
            <option value="Amazon">Amazon</option>
          </select>
        </div>
        <button
          onClick={handleRescan}
          disabled={scanning}
            className="hidden sm:flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-600 border border-coke-border disabled:opacity-50"
        >
          <Search className={`w-4 h-4 ${scanning ? 'animate-spin' : ''}`} />
          {scanning ? 'Scanning...' : 'Rescan Marketplaces'}
        </button>
        <div className="ml-auto text-[10px] sm:text-xs text-gray-500">
          {filteredListings.length} listings found{searchQuery ? ` for "Coca-Cola ${searchQuery}"` : ''}
        </div>
      </div>
      </div>

      {/* Listings — Desktop Table */}
      <div className="glass-card rounded-xl overflow-hidden hidden md:block">
        <table className="w-full">
          <thead>
            <tr className="border-b border-coke-border">
              <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-5 py-3">Product</th>
              <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-5 py-3">Marketplace</th>
              <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-5 py-3">Price</th>
              <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-5 py-3">Risk</th>
              <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-5 py-3">Status</th>
              <th className="text-left text-xs font-medium text-gray-500 uppercase tracking-wider px-5 py-3">Actions</th>
            </tr>
          </thead>
          <tbody>
            {filteredListings.map((item) => (
              <>
                <tr
                  key={item.id}
                  className="border-b border-coke-border/50 hover:bg-gray-50 cursor-pointer"
                  onClick={() => setExpandedId(expandedId === item.id ? null : item.id)}
                >
                  <td className="px-5 py-3">
                    <div className="flex items-center gap-3">
                      <img
                        src={item.image_url}
                        alt=""
                        className="w-10 h-10 rounded bg-gray-200 object-cover shrink-0"
                      />
                      <div className="min-w-0">
                        <a
                          href={item.product_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          onClick={e => e.stopPropagation()}
                          className="text-sm text-gray-800 truncate max-w-xs block hover:text-red-500 hover:underline transition-colors"
                          title={item.product_url}
                        >
                          {item.product_title}
                        </a>
                        <p className="text-xs text-gray-500">Seller: {item.seller_name}</p>
                      </div>
                    </div>
                  </td>
                  <td className="px-5 py-3">
                    <span className="text-sm text-gray-600">{item.marketplace}</span>
                  </td>
                  <td className="px-5 py-3">
                    <div>
                      <span className="text-sm font-bold text-gray-800">{formatCurrency(item.price)}</span>
                      <span className="text-xs text-gray-500 ml-1">/ {formatCurrency(item.expected_msrp)} MSRP</span>
                    </div>
                  </td>
                  <td className="px-5 py-3">
                    <RiskBadge score={item.risk_score} />
                  </td>
                  <td className="px-5 py-3">
                    <StatusBadge status={item.status} />
                  </td>
                  <td className="px-5 py-3">
                    <div className="flex items-center gap-2">
                      <button
                        onClick={(e) => { e.stopPropagation(); setExpandedId(expandedId === item.id ? null : item.id); }}
                        className="p-1.5 rounded bg-gray-100 hover:bg-gray-200 text-gray-400 hover:text-gray-700"
                        title="View details"
                      >
                        {expandedId === item.id ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                      </button>
                      <a
                        href={item.product_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        onClick={e => e.stopPropagation()}
                        className="p-1.5 rounded bg-blue-500/20 hover:bg-blue-500/30 text-blue-400 inline-flex"
                        title={`Open on ${item.marketplace}`}
                      >
                        <ExternalLink className="w-3.5 h-3.5" />
                      </a>
                      <button
                        onClick={(e) => { e.stopPropagation(); handleTakedown(item.id); }}
                        className="p-1.5 rounded bg-red-500/20 hover:bg-red-500/30 text-red-400"
                        title="Generate takedown"
                      >
                        <FileDown className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </td>
                </tr>
                {expandedId === item.id && (
                  <tr key={`${item.id}-detail`}>
                    <td colSpan={6} className="px-5 py-4 bg-gray-50">
                      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                        <div>
                          <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Risk Flags</h4>
                          <ul className="space-y-1">
                            {item.risk_flags?.map((flag, i) => (
                              <li key={i} className="flex items-start gap-2 text-xs text-gray-600">
                                <AlertTriangle className="w-3 h-3 text-yellow-400 mt-0.5 shrink-0" />
                                {flag}
                              </li>
                            ))}
                          </ul>
                        </div>
                        <div>
                          <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Seller Info</h4>
                          <div className="space-y-1 text-xs text-gray-600">
                            <p>Rating: <span className="text-gray-800">{item.seller_rating} / 5.0</span></p>
                            <p>Reviews: <span className="text-gray-800">{item.seller_reviews}</span></p>
                            <p>Authorized: <span className={item.is_authorized ? 'text-green-600' : 'text-red-500'}>{item.is_authorized ? 'Yes' : 'No'}</span></p>
                          </div>
                        </div>
                        <div>
                          <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Match</h4>
                          <div className="space-y-1 text-xs text-gray-600">
                            <p>Official Product: <span className="text-gray-800">{item.matched_official_product}</span></p>
                            <p>Image Similarity: <span className="text-gray-800">{(item.similarity_score * 100).toFixed(0)}%</span></p>
                            <a
                              href={item.product_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-1 mt-2 text-blue-500 hover:text-blue-600 hover:underline"
                            >
                              <ExternalLink className="w-3 h-3" />
                              View on {item.marketplace}
                            </a>
                          </div>
                        </div>
                      </div>
                    </td>
                  </tr>
                )}
              </>
            ))}
          </tbody>
        </table>
      </div>

      {/* Listings — Mobile Cards */}
      <div className="md:hidden space-y-3">
        {filteredListings.map((item) => (
          <div key={item.id} className="glass-card rounded-xl overflow-hidden">
            <div
              className="p-3 cursor-pointer"
              onClick={() => setExpandedId(expandedId === item.id ? null : item.id)}
            >
              <div className="flex gap-3">
                <img
                  src={item.image_url}
                  alt=""
                  className="w-14 h-14 rounded-lg bg-gray-200 object-cover shrink-0"
                />
                <div className="flex-1 min-w-0">
                  <a
                    href={item.product_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    onClick={e => e.stopPropagation()}
                    className="text-sm text-gray-800 font-medium line-clamp-2 hover:text-red-500 transition-colors"
                  >
                    {item.product_title}
                  </a>
                  <p className="text-[10px] text-gray-500 mt-0.5">Seller: {item.seller_name}</p>
                </div>
                {expandedId === item.id
                  ? <ChevronUp className="w-4 h-4 text-gray-400 shrink-0 mt-1" />
                  : <ChevronDown className="w-4 h-4 text-gray-400 shrink-0 mt-1" />
                }
              </div>
              <div className="flex items-center justify-between mt-2 pt-2 border-t border-coke-border/30">
                <div className="flex items-center gap-2">
                  <RiskBadge score={item.risk_score} />
                  <StatusBadge status={item.status} />
                </div>
                <div className="flex items-center gap-2">
                  <span className="text-xs text-gray-500">{item.marketplace}</span>
                  <span className="text-sm font-bold text-gray-800">{formatCurrency(item.price)}</span>
                </div>
              </div>
            </div>
            {expandedId === item.id && (
              <div className="px-3 pb-3 border-t border-coke-border/50 pt-3 space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <h4 className="text-[10px] font-semibold text-gray-500 uppercase mb-1">Risk Flags</h4>
                    <ul className="space-y-1">
                      {item.risk_flags?.map((flag, i) => (
                        <li key={i} className="flex items-start gap-1.5 text-[11px] text-gray-600">
                          <AlertTriangle className="w-3 h-3 text-yellow-400 mt-0.5 shrink-0" />
                          {flag}
                        </li>
                      ))}
                    </ul>
                  </div>
                  <div>
                    <h4 className="text-[10px] font-semibold text-gray-500 uppercase mb-1">Seller Info</h4>
                    <div className="space-y-0.5 text-[11px] text-gray-600">
                      <p>Rating: <span className="text-gray-800">{item.seller_rating}/5</span></p>
                      <p>Reviews: <span className="text-gray-800">{item.seller_reviews}</span></p>
                      <p>Auth: <span className={item.is_authorized ? 'text-green-600' : 'text-red-500'}>{item.is_authorized ? 'Yes' : 'No'}</span></p>
                    </div>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={item.product_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex-1 flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-blue-500/20 hover:bg-blue-500/30 text-blue-500 text-xs font-medium"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    View on {item.marketplace}
                  </a>
                  <button
                    onClick={(e) => { e.stopPropagation(); handleTakedown(item.id); }}
                    className="flex items-center justify-center gap-1.5 px-3 py-2 rounded-lg bg-red-500/20 hover:bg-red-500/30 text-red-400 text-xs font-medium"
                  >
                    <FileDown className="w-3.5 h-3.5" />
                    Takedown
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Takedown Modal */}
      {takedownResult && !takedownResult.error && (
        <div className="fixed inset-0 bg-black/30 backdrop-blur-sm flex items-center justify-center z-50"
          onClick={() => setTakedownResult(null)}
        >
          <div className="bg-coke-card border border-coke-border rounded-xl p-6 max-w-2xl w-full mx-4 max-h-[80vh] overflow-y-auto"
            onClick={e => e.stopPropagation()}
          >
            <h3 className="text-lg font-bold text-gray-800 mb-1">📋 Takedown Request Generated</h3>
            <p className="text-xs text-gray-500 mb-4">{takedownResult.type} — {takedownResult.marketplace}</p>
            <div className="bg-coke-darker rounded-lg p-4 mb-4">
              <pre className="text-xs text-gray-600 whitespace-pre-wrap font-mono leading-relaxed">
                {takedownResult.template}
              </pre>
            </div>
            <div className="flex justify-end gap-3">
              <button
                onClick={() => { navigator.clipboard.writeText(takedownResult.template); }}
                className="px-4 py-2 text-sm bg-gray-100 hover:bg-gray-200 rounded-lg text-gray-700"
              >
                Copy to Clipboard
              </button>
              <button
                onClick={() => setTakedownResult(null)}
                className="px-4 py-2 text-sm bg-coke-red hover:bg-red-600 rounded-lg text-white font-medium"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
