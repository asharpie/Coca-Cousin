import axios from 'axios';

const API_BASE = '/api/v1';

const client = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

// ── Client-side cache ─────────────────────────────────────────────
// Avoids redundant cold-start requests when navigating between pages.
// GET responses are cached in memory with a TTL; POST requests bypass cache.
const _cache = new Map();
const DEFAULT_TTL = 90_000;     // 90 seconds
const SHORT_TTL   = 10_000;     // 10 seconds for scan-status

function cacheKey(url, params) {
  return url + (params ? '?' + new URLSearchParams(params).toString() : '');
}

function cachedGet(url, opts = {}) {
  const key = cacheKey(url, opts.params);
  const hit = _cache.get(key);
  const ttl = url.includes('scan-status') ? SHORT_TTL : DEFAULT_TTL;
  if (hit && Date.now() - hit.ts < ttl) {
    return Promise.resolve(hit.data);
  }
  return client.get(url, opts).then(r => {
    _cache.set(key, { data: r.data, ts: Date.now() });
    // Keep cache from growing unbounded
    if (_cache.size > 100) {
      const oldest = _cache.keys().next().value;
      _cache.delete(oldest);
    }
    return r.data;
  });
}

// Dashboard
export const fetchDashboard = () => cachedGet('/dashboard/overview');

// Counterfeit — data is always cached / instant; background scan handles heavy work
export const fetchCounterfeitListings = (params) => cachedGet('/counterfeit/listings', { params });
export const fetchCounterfeitSummary = () => cachedGet('/counterfeit/summary');
export const generateTakedown = (id) => client.post(`/counterfeit/takedown/${id}`).then(r => r.data);
export const fetchOfficialProducts = () => cachedGet('/counterfeit/official-products');
export const rescanMarketplaces = () => { _cache.clear(); return client.post('/counterfeit/rescan').then(r => r.data); };
export const clearCounterfeitCache = () => { for (const k of _cache.keys()) { if (k.includes('/counterfeit/')) _cache.delete(k); } };
export const scanMarketplace = (query) => client.get('/counterfeit/scan', { params: { query }, timeout: 120000 }).then(r => r.data);
export const fetchCounterfeitScanStatus = () => client.get('/counterfeit/scan-status').then(r => r.data);

/**
 * Stream a sub-category scan via SSE.  Calls `onResults(items, phase)` each
 * time a batch arrives (phase = "cached" | "live") and `onDone(meta)` at the end.
 * Returns an abort function.
 */
export function streamScanMarketplace(query, { onResults, onDone, onError }) {
  const controller = new AbortController();
  const url = `${API_BASE}/counterfeit/scan-stream?query=${encodeURIComponent(query)}`;

  (async () => {
    try {
      const res = await fetch(url, { signal: controller.signal });
      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        // Parse SSE frames from the buffer
        const frames = buffer.split('\n\n');
        buffer = frames.pop(); // keep incomplete frame in buffer

        for (const frame of frames) {
          if (!frame.trim()) continue;
          let eventType = 'message';
          let data = '';
          for (const line of frame.split('\n')) {
            if (line.startsWith('event: ')) eventType = line.slice(7).trim();
            else if (line.startsWith('data: ')) data = line.slice(6);
          }
          if (!data) continue;
          const parsed = JSON.parse(data);
          if (eventType === 'cached' || eventType === 'live') {
            onResults(parsed, eventType);
          } else if (eventType === 'done') {
            onDone?.(parsed);
          }
        }
      }
    } catch (err) {
      if (err.name !== 'AbortError') onError?.(err);
    }
  })();

  return () => controller.abort();
}

// Domains — data is always cached / instant; background scan handles heavy work
export const fetchFlaggedDomains = (params) => cachedGet('/domains/flagged', { params });
export const fetchDomainsSummary = () => cachedGet('/domains/summary');
export const fetchDomainReport = (id) => cachedGet(`/domains/report/${id}`);
export const analyzeDomain = (domain) => client.get('/domains/analyze', { params: { domain }, timeout: 60000 }).then(r => r.data);
export const scanDomains = () => cachedGet('/domains/scan');
export const rescanDomains = () => { _cache.clear(); return client.post('/domains/rescan').then(r => r.data); };
export const fetchDomainScanStatus = () => cachedGet('/domains/scan-status');

// Ambush Marketing — data is always cached / instant; background scan handles heavy work
export const fetchAmbushIncidents = (params) => cachedGet('/ambush/incidents', { params });
export const fetchAmbushSummary = () => cachedGet('/ambush/summary');
export const fetchAmbushTimeline = () => cachedGet('/ambush/timeline');
export const fetchAmbushScanStatus = () => cachedGet('/ambush/scan-status');
export const rescanAmbush = () => { _cache.clear(); return client.post('/ambush/rescan').then(r => r.data); };

// Sentiment — data is always cached / instant; background scan handles heavy work
export const fetchSentimentPosts = (params) => cachedGet('/sentiment/posts', { params });
export const fetchSentimentSummary = () => cachedGet('/sentiment/summary');
export const fetchSentimentTimeseries = (hours) => cachedGet('/sentiment/timeseries', { params: { hours } });
export const fetchCrisisCheck = () => cachedGet('/sentiment/crisis');
export const fetchLiveMatch = (match) => cachedGet('/sentiment/live-match', { params: { match } });
export const fetchTrending = () => cachedGet('/sentiment/trending');
export const fetchFraudAlerts = () => cachedGet('/sentiment/fraud-alerts');
export const fetchSecurityThreats = () => cachedGet('/sentiment/security-threats');
export const fetchAISummary = () => cachedGet('/sentiment/ai-summary');
export const fetchScanStatus = () => cachedGet('/sentiment/scan-status');
export const rescanSentiment = () => { _cache.clear(); return client.post('/sentiment/rescan').then(r => r.data); };

// AI Chat
export const sendChatMessage = (message, history = []) =>
  client.post('/chat/message', { message, history }, { timeout: 60000 }).then(r => r.data);

export default client;
