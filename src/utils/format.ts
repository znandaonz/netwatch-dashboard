/**
 * Formatting helpers for network metrics, rates, timestamps, and severity thresholds.
 */

export function formatBps(bps: number | null | undefined): string {
  if (bps === null || bps === undefined) return '--';
  if (bps >= 1e9) return `${(bps / 1e9).toFixed(2)} Gbps`;
  if (bps >= 1e6) return `${(bps / 1e6).toFixed(1)} Mbps`;
  if (bps >= 1e3) return `${(bps / 1e3).toFixed(1)} Kbps`;
  return `${Math.round(bps)} bps`;
}

export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined) return '--';
  return `${value.toFixed(digits)}%`;
}

export function formatLatency(ms: number | null | undefined): string {
  if (ms === null || ms === undefined) return '--';
  return `${ms.toFixed(ms < 10 ? 2 : 1)} ms`;
}

export function formatTimestamp(isoString: string | null | undefined): string {
  if (!isoString) return 'Never';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit', second: '2-digit'});
}

export function formatShortTime(isoString: string | null | undefined): string {
  if (!isoString) return '--';
  const date = new Date(isoString);
  if (Number.isNaN(date.getTime())) return isoString;
  return date.toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'});
}

export function formatRelativeTime(isoString: string | null | undefined): string {
  if (!isoString) return 'never';
  const ts = new Date(isoString).getTime();
  if (Number.isNaN(ts)) return isoString;
  const diffSec = Math.max(0, Math.floor((Date.now() - ts) / 1000));
  if (diffSec < 60) return `${diffSec}s ago`;
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.floor(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return `${Math.floor(diffHr / 24)}d ago`;
}

export function getHealthTier(score: number): {
  label: string;
  stroke: string;
  textClass: string;
} {
  if (score >= 90) {
    return {label: 'Optimal', stroke: '#10b981', textClass: 'text-emerald-400'};
  }
  if (score >= 70) {
    return {label: 'Degraded', stroke: '#f59e0b', textClass: 'text-amber-400'};
  }
  return {label: 'Critical', stroke: '#f43f5e', textClass: 'text-rose-400'};
}

export function getUtilizationTone(value: number | null | undefined, warn = 70, crit = 85): {
  text: string;
  bar: string;
} {
  if (value === null || value === undefined) {
    return {text: 'text-slate-400', bar: 'bg-slate-700'};
  }
  if (value >= crit) {
    return {text: 'text-rose-400', bar: 'bg-rose-500'};
  }
  if (value >= warn) {
    return {text: 'text-amber-400', bar: 'bg-amber-500'};
  }
  return {text: 'text-slate-100', bar: 'bg-sky-500'};
}
