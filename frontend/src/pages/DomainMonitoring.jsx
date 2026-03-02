import { useState, useEffect, useRef, useCallback } from 'react';
import {
  Globe, ShieldAlert, Lock, Unlock, Calendar,
  Server, AlertTriangle, ExternalLink, FileText,
  ChevronDown, ChevronUp, Search, RefreshCw, Loader, X
} from 'lucide-react';
import { fetchFlaggedDomains, fetchDomainsSummary, fetchDomainReport, analyzeDomain, rescanDomains, fetchDomainScanStatus } from '../api/client';
import StatCard from '../components/StatCard';
import RiskBadge, { StatusBadge } from '../components/Badges';
import { timeAgo } from '../utils/helpers';

export default function DomainMonitoring() {
  const [domains, setDomains] = useState([]);
  const [summary, setSummary] = useState(null);
  const [scanning, setScanning] = useState(false);
  const [hasData, setHasData] = useState(false);
  const [scannedAt, setScannedAt] = useState(null);
  const [expandedId, setExpandedId] = useState(null);
  const [report, setReport] = useState(null);
  const [analyzeInput, setAnalyzeInput] = useState('');
  const [analyzeResult, setAnalyzeResult] = useState(null);
  const [analyzing, setAnalyzing] = useState(false);

  const wasScanning = useRef(false);

  const loadData = useCallback(async () => {
    try {
      const [d, s] = await Promise.all([fetchFlaggedDomains(), fetchDomainsSummary()]);
      setDomains(d);
      setSummary(s);
      if (s && s.total_flagged > 0) setHasData(true);
    } catch (e) { console.error(e); }
  }, []);

  // Poll scan status every 2s
  useEffect(() => {
    let timer;
    function poll() {
      fetchDomainScanStatus()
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

  // Load data on mount
  useEffect(() => { loadData(); }, [loadData]);

  const handleRescan = async () => {
    try {
      await rescanDomains();
    } catch (e) { console.error(e); }
  };

  const handleAnalyze = async () => {
    if (!analyzeInput.trim()) return;
    setAnalyzing(true);
    try {
      const r = await analyzeDomain(analyzeInput.trim());
      setAnalyzeResult(r);
    } catch (e) { console.error(e); }
    finally { setAnalyzing(false); }
  };

  const handleReport = async (id) => {
    try {
      const r = await fetchDomainReport(id);
      setReport(r);
    } catch (e) { console.error(e); }
  };

  if (!hasData && scanning) {
    return (
      <div className="flex flex-col items-center justify-center h-full gap-4">
        <div className="w-8 h-8 border-2 border-orange-400 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm text-gray-500">Initial scan running — checking Certificate Transparency logs…</p>
        <p className="text-xs text-gray-400">Results will appear automatically when ready.</p>
      </div>
    );
  }

  return (
    <div className="p-4 sm:p-6 space-y-4 sm:space-y-6 max-w-[1600px] mx-auto">
      {/* Scan-in-progress banner */}
      {scanning && hasData && (
        <div className="flex items-center gap-2 px-4 py-2 rounded-lg bg-orange-500/10 border border-orange-500/20">
          <div className="w-3.5 h-3.5 border-2 border-orange-400 border-t-transparent rounded-full animate-spin" />
          <span className="text-xs text-orange-500">Refreshing domain data in background — current results still visible…</span>
        </div>
      )}

      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-lg bg-orange-500/20">
            <Globe className="w-5 h-5 sm:w-6 sm:h-6 text-orange-400" />
          </div>
          <div>
            <h1 className="text-lg sm:text-xl font-bold text-gray-800">Fake Domain & Phishing Detection</h1>
            <p className="text-xs sm:text-sm text-gray-500 hidden sm:block">Live scanning via Certificate Transparency logs, RDAP & HTTP probing</p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <button onClick={handleRescan} disabled={scanning}
            className="flex items-center gap-2 px-4 py-2 bg-orange-500 hover:bg-orange-600 disabled:opacity-50 text-white rounded-lg text-sm font-medium transition-colors">
            {scanning ? <Loader className="w-4 h-4 animate-spin" /> : <RefreshCw className="w-4 h-4" />}
            {scanning ? 'Scanning CT Logs…' : 'Rescan'}
          </button>
          {scannedAt && (
            <span className="text-[10px] text-gray-500">
              Updated {new Date(scannedAt).toLocaleTimeString()}
            </span>
          )}
        </div>
      </div>

      {/* Domain Analyzer */}
      <div className="glass-card rounded-xl p-4">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2 flex-1">
            <Search className="w-4 h-4 text-gray-500" />
            <input value={analyzeInput} onChange={e => setAnalyzeInput(e.target.value)}
              placeholder="Analyze a specific domain (e.g. fake-cocacola.shop)"
              onKeyDown={e => e.key === 'Enter' && handleAnalyze()}
              className="flex-1 bg-transparent text-sm text-gray-700 placeholder-gray-400 outline-none" />
          </div>
          <button onClick={handleAnalyze} disabled={analyzing}
            className="px-4 py-1.5 bg-orange-500/20 hover:bg-orange-500/30 text-orange-400 rounded-lg text-sm font-medium">
            {analyzing ? <Loader className="w-4 h-4 animate-spin" /> : 'Analyze'}
          </button>
        </div>

        {/* Analyze result */}
        {analyzeResult && (
          <div className="mt-3 pt-3 border-t border-coke-border/50">
            <div className="flex items-center justify-between mb-2">
              <div className="flex items-center gap-3">
                <RiskBadge score={analyzeResult.risk_score} />
                <span className="text-sm font-mono text-gray-800">{analyzeResult.domain}</span>
                {analyzeResult.is_typosquat && (
                  <span className="px-1.5 py-0.5 bg-yellow-500/20 text-yellow-400 border border-yellow-500/30 rounded text-[10px] font-bold">TYPOSQUAT</span>
                )}
              </div>
              <button onClick={() => setAnalyzeResult(null)} className="text-gray-400 hover:text-gray-600">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="flex flex-wrap gap-3 text-xs text-gray-600">
              {analyzeResult.has_ssl != null && (
                <span className="flex items-center gap-1">
                  {analyzeResult.has_ssl ? <Lock className="w-3 h-3 text-green-400" /> : <Unlock className="w-3 h-3 text-red-400" />}
                  {analyzeResult.has_ssl ? 'SSL' : 'No SSL'}
                </span>
              )}
              {analyzeResult.registrar && analyzeResult.registrar !== 'Unknown' && (
                <span>Registrar: {analyzeResult.registrar}</span>
              )}
              {analyzeResult.hosting_provider && analyzeResult.hosting_provider !== 'Unknown' && (
                <span>Host: {analyzeResult.hosting_provider}</span>
              )}
              {analyzeResult.is_live != null && (
                <span className={analyzeResult.is_live ? 'text-green-400' : 'text-gray-500'}>
                  {analyzeResult.is_live ? '● Live' : '○ Offline'}
                </span>
              )}
            </div>
            {analyzeResult.risk_flags?.length > 0 && (
              <ul className="mt-2 space-y-1">
                {analyzeResult.risk_flags.map((f, i) => (
                  <li key={i} className="flex items-start gap-2 text-xs text-gray-300">
                    <AlertTriangle className="w-3 h-3 text-yellow-400 mt-0.5 shrink-0" />
                    {f}
                  </li>
                ))}
              </ul>
            )}
            {analyzeResult.content_analysis && (
              <p className="mt-2 text-xs text-gray-500">{analyzeResult.content_analysis}</p>
            )}
          </div>
        )}
      </div>

      {/* Stats */}
      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-5 gap-2 sm:gap-3">
          <StatCard label="Domains Flagged" value={summary.total_flagged} color="text-orange-400" />
          <StatCard label="High Risk" value={summary.high_risk} color="text-red-400" />
          <StatCard label="Typosquats" value={summary.typosquats} color="text-yellow-400" />
          <StatCard label="Takedowns" value={summary.takedowns_initiated} color="text-green-400" />
          <StatCard label="Avg Risk Score" value={summary.avg_risk_score} color="text-orange-400" />
        </div>
      )}

      {/* Domain Cards */}
      <div className="space-y-3">
        {domains.map((domain) => (
          <div key={domain.id} className="glass-card rounded-xl overflow-hidden">
            {/* Header Row */}
            <div
              className="flex flex-col sm:flex-row sm:items-center justify-between px-3 sm:px-5 py-3 sm:py-4 cursor-pointer hover:bg-gray-50 gap-2"
              onClick={() => setExpandedId(expandedId === domain.id ? null : domain.id)}
            >
              <div className="flex items-center gap-3 sm:gap-4 min-w-0">
                <RiskBadge score={domain.risk_score} />
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <h3 className="text-xs sm:text-sm font-bold text-gray-800 font-mono truncate">{domain.domain}</h3>
                    {domain.is_typosquat && (
                      <span className="px-1.5 py-0.5 bg-yellow-500/20 text-yellow-400 border border-yellow-500/30 rounded text-[10px] font-bold">
                        TYPOSQUAT
                      </span>
                    )}
                  </div>
                  <p className="text-xs text-gray-500 mt-0.5">{domain.page_title}</p>
                </div>
              </div>
              <div className="flex items-center gap-2 sm:gap-3 ml-auto sm:ml-0">
                <StatusBadge status={domain.status} />
                <div className="items-center gap-1.5 text-xs text-gray-500 hidden sm:flex">
                  {domain.has_ssl ? (
                    <Lock className="w-3 h-3 text-green-400" />
                  ) : (
                    <Unlock className="w-3 h-3 text-red-400" />
                  )}
                  <span>{domain.has_ssl ? 'SSL' : 'No SSL'}</span>
                </div>
                {expandedId === domain.id ? (
                  <ChevronUp className="w-4 h-4 text-gray-400" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-gray-400" />
                )}
              </div>
            </div>

            {/* Expanded Details */}
            {expandedId === domain.id && (
              <div className="px-3 sm:px-5 pb-3 sm:pb-4 border-t border-coke-border/50 pt-3 sm:pt-4">
                <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
                  {/* Risk Flags */}
                  <div>
                    <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Risk Flags</h4>
                    <ul className="space-y-1.5">
                      {domain.risk_flags?.map((flag, i) => (
                        <li key={i} className="flex items-start gap-2 text-xs text-gray-600">
                          <AlertTriangle className="w-3 h-3 text-yellow-400 mt-0.5 shrink-0" />
                          {flag}
                        </li>
                      ))}
                    </ul>
                  </div>

                  {/* Registration Info */}
                  <div>
                    <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">Registration Info</h4>
                    <div className="space-y-2 text-xs text-gray-600">
                      <div className="flex items-center gap-2">
                        <Calendar className="w-3 h-3 text-gray-500" />
                        <span>Registered: {domain.registration_date ? new Date(domain.registration_date).toLocaleDateString() : 'Unknown'}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Globe className="w-3 h-3 text-gray-500" />
                        <span>Registrar: {domain.registrar || 'Unknown'}</span>
                      </div>
                      <div className="flex items-center gap-2">
                        <Server className="w-3 h-3 text-gray-500" />
                        <span>Hosting: {domain.hosting_provider || 'Unknown'}</span>
                      </div>
                      {domain.typosquat_target && (
                        <div className="flex items-center gap-2">
                          <ShieldAlert className="w-3 h-3 text-yellow-400" />
                          <span>Target: <span className="text-gray-800 font-mono">{domain.typosquat_target}</span></span>
                        </div>
                      )}
                    </div>
                  </div>

                  {/* Content Analysis */}
                  <div>
                    <h4 className="text-xs font-semibold text-gray-500 uppercase mb-2">AI Content Analysis</h4>
                    <p className="text-xs text-gray-600 leading-relaxed">{domain.content_analysis}</p>
                    <button
                      onClick={() => handleReport(domain.id)}
                      className="mt-3 flex items-center gap-1.5 px-3 py-1.5 bg-orange-500/20 hover:bg-orange-500/30 text-orange-400 rounded-lg text-xs font-medium"
                    >
                      <FileText className="w-3 h-3" />
                      Generate Full Report
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {/* Report Modal */}
      {report && !report.error && (
        <div className="fixed inset-0 bg-black/30 backdrop-blur-sm flex items-center justify-center z-50"
          onClick={() => setReport(null)}
        >
          <div className="bg-coke-card border border-coke-border rounded-xl p-6 max-w-2xl w-full mx-4 max-h-[80vh] overflow-y-auto"
            onClick={e => e.stopPropagation()}
          >
            <h3 className="text-lg font-bold text-gray-800 mb-1">🔍 Investigation Report</h3>
            <p className="text-xs text-gray-500 font-mono mb-4">{report.domain}</p>

            <div className="space-y-4">
              <div>
                <h4 className="text-xs font-semibold text-gray-500 uppercase mb-1">Summary</h4>
                <p className="text-sm text-gray-600">{report.investigation_report?.summary}</p>
              </div>
              <div>
                <h4 className="text-xs font-semibold text-gray-500 uppercase mb-1">Recommendation</h4>
                <p className="text-sm text-gray-800 font-medium">{report.investigation_report?.recommendation}</p>
              </div>
            </div>

            <div className="flex justify-end mt-4">
              <button
                onClick={() => setReport(null)}
                className="px-4 py-2 text-sm bg-orange-500 hover:bg-orange-600 rounded-lg text-white font-medium"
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
