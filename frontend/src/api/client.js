import axios from 'axios';

const API_BASE = '/api/v1';

const client = axios.create({
  baseURL: API_BASE,
  timeout: 30000,
  headers: { 'Content-Type': 'application/json' },
});

// Dashboard
export const fetchDashboard = () => client.get('/dashboard/overview').then(r => r.data);

// Counterfeit — data is always cached / instant; background scan handles heavy work
export const fetchCounterfeitListings = (params) => client.get('/counterfeit/listings', { params }).then(r => r.data);
export const fetchCounterfeitSummary = () => client.get('/counterfeit/summary').then(r => r.data);
export const generateTakedown = (id) => client.post(`/counterfeit/takedown/${id}`).then(r => r.data);
export const fetchOfficialProducts = () => client.get('/counterfeit/official-products').then(r => r.data);
export const rescanMarketplaces = () => client.post('/counterfeit/rescan').then(r => r.data);
export const scanMarketplace = (query) => client.get('/counterfeit/scan', { params: { query }, timeout: 120000 }).then(r => r.data);
export const fetchCounterfeitScanStatus = () => client.get('/counterfeit/scan-status').then(r => r.data);

// Domains — data is always cached / instant; background scan handles heavy work
export const fetchFlaggedDomains = (params) => client.get('/domains/flagged', { params }).then(r => r.data);
export const fetchDomainsSummary = () => client.get('/domains/summary').then(r => r.data);
export const fetchDomainReport = (id) => client.get(`/domains/report/${id}`).then(r => r.data);
export const analyzeDomain = (domain) => client.get('/domains/analyze', { params: { domain }, timeout: 60000 }).then(r => r.data);
export const scanDomains = () => client.get('/domains/scan').then(r => r.data);
export const rescanDomains = () => client.post('/domains/rescan').then(r => r.data);
export const fetchDomainScanStatus = () => client.get('/domains/scan-status').then(r => r.data);

// Ambush Marketing — data is always cached / instant; background scan handles heavy work
export const fetchAmbushIncidents = (params) => client.get('/ambush/incidents', { params }).then(r => r.data);
export const fetchAmbushSummary = () => client.get('/ambush/summary').then(r => r.data);
export const fetchAmbushTimeline = () => client.get('/ambush/timeline').then(r => r.data);
export const fetchAmbushScanStatus = () => client.get('/ambush/scan-status').then(r => r.data);
export const rescanAmbush = () => client.post('/ambush/rescan').then(r => r.data);

// Sentiment — data is always cached / instant; background scan handles heavy work
export const fetchSentimentPosts = (params) => client.get('/sentiment/posts', { params }).then(r => r.data);
export const fetchSentimentSummary = () => client.get('/sentiment/summary').then(r => r.data);
export const fetchSentimentTimeseries = (hours) => client.get('/sentiment/timeseries', { params: { hours } }).then(r => r.data);
export const fetchCrisisCheck = () => client.get('/sentiment/crisis').then(r => r.data);
export const fetchLiveMatch = (match) => client.get('/sentiment/live-match', { params: { match } }).then(r => r.data);
export const fetchTrending = () => client.get('/sentiment/trending').then(r => r.data);
export const fetchFraudAlerts = () => client.get('/sentiment/fraud-alerts').then(r => r.data);
export const fetchSecurityThreats = () => client.get('/sentiment/security-threats').then(r => r.data);
export const fetchAISummary = () => client.get('/sentiment/ai-summary').then(r => r.data);
export const fetchScanStatus = () => client.get('/sentiment/scan-status').then(r => r.data);
export const rescanSentiment = () => client.post('/sentiment/rescan').then(r => r.data);

// AI Chat
export const sendChatMessage = (message, history = []) =>
  client.post('/chat/message', { message, history }, { timeout: 60000 }).then(r => r.data);

export default client;
