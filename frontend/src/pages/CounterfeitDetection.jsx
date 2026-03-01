import { useState, useEffect, useRef, useCallback } from 'react';
import {
  ShieldAlert, Search, Filter, FileDown,
  ExternalLink, AlertTriangle, ChevronDown, ChevronUp, Eye
} from 'lucide-react';
import { fetchCounterfeitListings, fetchCounterfeitSummary, generateTakedown, rescanMarketplaces, scanMarketplace, fetchCounterfeitScanStatus } from '../api/client';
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

  const loadData = useCallback(() => {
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
      await rescanMarketplaces();
      setSearchQuery('');
      setSearchInput('');
    } catch (e) {
      console.error(e);
    }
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
    setSearchScanning(true);
    try {
      const res = await scanMarketplace(q);
      const results = res.results || [];
      setListings(results);
      // Build summary from scan results
      const high = results.filter(l => l.risk_score >= 80).length;
      const med = results.filter(l => l.risk_score >= 50 && l.risk_score < 80).length;
      const low = results.filter(l => l.risk_score < 50).length;
      const byMp = {};
      results.forEach(l => { byMp[l.marketplace] = (byMp[l.marketplace] || 0) + 1; });
      setSummary({
        total_flagged: results.length,
        high_risk: high,
        medium_risk: med,
        low_risk: low,
        takedowns_sent: results.filter(l => l.status === 'takedown_sent').length,
        removed: results.filter(l => l.status === 'removed').length,
        by_marketplace: byMp,
        avg_risk_score: results.length ? Math.round(results.reduce((s, l) => s + l.risk_score, 0) / results.length * 10) / 10 : 0,
        total_value_at_risk: results.reduce((s, l) => s + l.price, 0),
      });
    } catch (e) {
      console.error(e);
    } finally {
      setSearchScanning(false);
    }
  };

  const handleCategoryClick = (category) => {
    setSearchInput(category);
    setSearchQuery(category);
    setSearchScanning(true);
    scanMarketplace(category)
      .then(res => {
        const results = res.results || [];
        setListings(results);
        const high = results.filter(l => l.risk_score >= 80).length;
        const med = results.filter(l => l.risk_score >= 50 && l.risk_score < 80).length;
        const low = results.filter(l => l.risk_score < 50).length;
        const byMp = {};
        results.forEach(l => { byMp[l.marketplace] = (byMp[l.marketplace] || 0) + 1; });
        setSummary({
          total_flagged: results.length,
          high_risk: high, medium_risk: med, low_risk: low,
          takedowns_sent: 0, removed: 0,
          by_marketplace: byMp,
          avg_risk_score: results.length ? Math.round(results.reduce((s, l) => s + l.risk_score, 0) / results.length * 10) / 10 : 0,
          total_value_at_risk: results.reduce((s, l) => s + l.price, 0),
        });
      })
      .catch(console.error)
      .finally(() => { setSearchScanning(false); });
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
    <div className="p-6 space-y-6 max-w-[1600px] mx-auto">
      {/* Scan-in-progress banner */}
      {scanning && hasData && (
        <div className="flex items-center gap-2 px-4 py-2 rounded-lg bg-red-500/10 border border-red-500/20">
          <div className="w-3.5 h-3.5 border-2 border-red-400 border-t-transparent rounded-full animate-spin" />
          <span className="text-xs text-red-500">Refreshing marketplace data in background — current results still visible…</span>
        </div>
      )}

      {/* Header */}
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-red-500/20">
            <ShieldAlert className="w-6 h-6 text-red-400" />
          </div>
          <div>
            <h1 className="text-xl font-bold text-gray-800">Counterfeit Merchandise Detection</h1>
            <p className="text-sm text-gray-500">Scrapes Coca-Cola Store products, then searches eBay & Amazon for counterfeits</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button onClick={handleRescan} disabled={scanning}
            className="flex items-center gap-2 px-3 py-1.5 bg-red-500/20 hover:bg-red-500/30 text-red-400 rounded-lg text-sm font-medium disabled:opacity-50">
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
        <div className="grid grid-cols-2 md:grid-cols-4 lg:grid-cols-6 gap-3">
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
          <form onSubmit={handleSearch} className="flex items-center gap-2 bg-coke-card rounded-lg px-3 py-2 border border-coke-border flex-1 min-w-[260px] max-w-lg">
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
            onClick={handleRescan}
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
        <div className="flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 bg-coke-card rounded-lg px-3 py-2 border border-coke-border">
          <Filter className="w-4 h-4 text-gray-400" />
          <select
            className="bg-transparent text-sm text-gray-600 outline-none"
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
            className="bg-transparent text-sm text-gray-600 outline-none"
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
            className="flex items-center gap-2 px-4 py-2 text-sm font-medium rounded-lg bg-gray-100 hover:bg-gray-200 text-gray-600 border border-coke-border disabled:opacity-50"
        >
          <Search className={`w-4 h-4 ${scanning ? 'animate-spin' : ''}`} />
          {scanning ? 'Scanning...' : 'Rescan Marketplaces'}
        </button>
        <div className="ml-auto text-xs text-gray-500">
          {filteredListings.length} listings found{searchQuery ? ` for "Coca-Cola ${searchQuery}"` : ''}
        </div>
      </div>
      </div>

      {/* Listings Table */}
      <div className="glass-card rounded-xl overflow-hidden">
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
