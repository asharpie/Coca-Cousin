import { clsx } from 'clsx';

export function cn(...inputs) {
  return clsx(inputs);
}

export function getRiskColor(score) {
  if (score >= 80) return 'risk-critical';
  if (score >= 60) return 'risk-high';
  if (score >= 40) return 'risk-medium';
  return 'risk-low';
}

export function getRiskBgColor(score) {
  if (score >= 80) return 'risk-bg-critical';
  if (score >= 60) return 'risk-bg-high';
  if (score >= 40) return 'risk-bg-medium';
  return 'risk-bg-low';
}

export function getRiskLabel(score) {
  if (score >= 80) return 'Critical';
  if (score >= 60) return 'High';
  if (score >= 40) return 'Medium';
  return 'Low';
}

export function getLevelColor(level) {
  const colors = {
    critical: 'text-red-600',
    high: 'text-orange-500',
    medium: 'text-yellow-600',
    low: 'text-green-600',
  };
  return colors[level] || 'text-gray-500';
}

export function getLevelBgColor(level) {
  const colors = {
    critical: 'bg-red-500/20 text-red-600 border border-red-500/30',
    high: 'bg-orange-500/20 text-orange-500 border border-orange-500/30',
    medium: 'bg-yellow-500/20 text-yellow-600 border border-yellow-500/30',
    low: 'bg-green-500/20 text-green-600 border border-green-500/30',
  };
  return colors[level] || 'bg-gray-500/20 text-gray-500 border border-gray-500/30';
}

export function formatNumber(num) {
  if (num >= 1000000) return (num / 1000000).toFixed(1) + 'M';
  if (num >= 1000) return (num / 1000).toFixed(1) + 'K';
  return num?.toString() || '0';
}

export function formatCurrency(amount) {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(amount);
}

export function timeAgo(dateString) {
  const date = new Date(dateString);
  const now = new Date();
  const seconds = Math.floor((now - date) / 1000);
  if (seconds < 60) return 'just now';
  const minutes = Math.floor(seconds / 60);
  if (minutes < 60) return `${minutes}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  return `${days}d ago`;
}

export function getSentimentColor(sentiment) {
  const colors = {
    positive: 'text-green-600',
    negative: 'text-red-500',
    neutral: 'text-gray-500',
    mixed: 'text-yellow-600',
  };
  return colors[sentiment] || 'text-gray-500';
}

export function getSentimentBg(sentiment) {
  const colors = {
    positive: 'bg-green-500/20 text-green-600',
    negative: 'bg-red-500/20 text-red-500',
    neutral: 'bg-gray-500/20 text-gray-500',
    mixed: 'bg-yellow-500/20 text-yellow-600',
  };
  return colors[sentiment] || 'bg-gray-500/20 text-gray-500';
}

export function getStatusBadge(status) {
  const styles = {
    flagged: 'bg-red-500/20 text-red-600 border-red-500/30',
    detected: 'bg-red-500/20 text-red-600 border-red-500/30',
    reviewed: 'bg-yellow-500/20 text-yellow-600 border-yellow-500/30',
    under_review: 'bg-yellow-500/20 text-yellow-600 border-yellow-500/30',
    takedown_sent: 'bg-orange-500/20 text-orange-500 border-orange-500/30',
    legal_action: 'bg-purple-500/20 text-purple-600 border-purple-500/30',
    removed: 'bg-green-500/20 text-green-600 border-green-500/30',
    taken_down: 'bg-green-500/20 text-green-600 border-green-500/30',
    resolved: 'bg-green-500/20 text-green-600 border-green-500/30',
    active: 'bg-red-500/20 text-red-600 border-red-500/30',
    low_risk: 'bg-blue-500/20 text-blue-600 border-blue-500/30',
    official: 'bg-green-500/20 text-green-600 border-green-500/30',
  };
  return styles[status] || 'bg-gray-500/20 text-gray-500 border-gray-500/30';
}
