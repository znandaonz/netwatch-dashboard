import {
  Activity,
  AlertTriangle,
  ArrowDownUp,
  Cpu,
  Gauge,
  Server,
} from 'lucide-react';
import type {FleetOverview} from '../../types/noc';
import {
  formatBps,
  formatLatency,
  formatPercent,
  getHealthTier,
} from '../../utils/format';
import {HealthScoreRing} from '../ui/HealthScoreRing';
import {LoadingCardSkeleton} from '../ui/EmptyState';

interface OverviewKPIsProps {
  overview: FleetOverview | null;
  isLoading: boolean;
  onOpenAlerts: () => void;
}

export function OverviewKPIs({overview, isLoading, onOpenAlerts}: OverviewKPIsProps) {
  if (isLoading || !overview) {
    return (
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {Array.from({length: 6}).map((_, idx) => (
          <LoadingCardSkeleton key={idx} height="h-32" />
        ))}
      </div>
    );
  }

  const tier = overview.health_score === null
    ? {label: 'No fresh data', textClass: 'text-slate-400'}
    : getHealthTier(overview.health_score);

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
      {/* 1. Overall Network Health Score */}
      <div className="min-w-0 h-full p-4 rounded-xl bg-[#0f1623] border border-slate-800/90 flex items-center justify-between gap-3">
        <div className="min-w-0 flex-1">
          <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wider truncate">
            Health Score
          </div>
          <div className={`mt-1.5 text-lg font-semibold ${tier.textClass}`}>
            {tier.label}
          </div>
          <p className="mt-1 text-[11px] font-mono text-slate-500 truncate">
            {overview.fresh_devices ?? 0} fresh / {overview.stale_devices ?? 0} stale
          </p>
        </div>
        <HealthScoreRing score={overview.health_score} size={74} />
      </div>

      {/* 2. Availability + Up / Down */}
      <div className="min-w-0 h-full p-4 rounded-xl bg-[#0f1623] border border-slate-800/90 flex flex-col justify-between gap-2">
        <div className="flex items-center justify-between gap-2 text-[11px] font-medium text-slate-400 uppercase tracking-wider">
          <span className="truncate">Availability</span>
          <Server className="w-3.5 h-3.5 text-sky-400 shrink-0" />
        </div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-1">
          <span className="text-2xl font-bold font-mono tabular-nums text-slate-50">
            {formatPercent(overview.availability_pct)}
          </span>
          <span className="text-xs font-mono tabular-nums whitespace-nowrap">
            <span className="text-emerald-400">{overview.online_devices} up</span>
            <span className="text-slate-600 mx-1">/</span>
            <span className={overview.offline_devices > 0 ? 'text-rose-400' : 'text-slate-400'}>
              {overview.offline_devices} down
            </span>
            {overview.unknown_devices > 0 && (
              <span className="text-slate-400 ml-1">/ {overview.unknown_devices} unknown</span>
            )}
          </span>
        </div>
        <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
          <div
            className="h-full rounded-full bg-emerald-500 transition-all duration-500"
            style={{width: `${Math.min(100, Math.max(0, overview.availability_pct ?? 0))}%`}}
          />
        </div>
      </div>

      {/* 3. Active Alerts */}
      <button
        type="button"
        onClick={onOpenAlerts}
        className="w-full min-w-0 h-full text-left p-4 rounded-xl bg-[#0f1623] border border-slate-800/90 hover:border-slate-700 transition-colors flex flex-col justify-between gap-2 cursor-pointer"
      >
        <div className="flex items-center justify-between gap-2 text-[11px] font-medium text-slate-400 uppercase tracking-wider">
          <span className="truncate">Active Alerts</span>
          <AlertTriangle
            className={`w-3.5 h-3.5 shrink-0 ${
              overview.alerts.critical > 0
                ? 'text-rose-400'
                : overview.alerts.warning > 0
                  ? 'text-amber-400'
                  : 'text-emerald-400'
            }`}
          />
        </div>
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1">
          <span className="text-2xl font-bold font-mono tabular-nums text-slate-50">
            {overview.alerts.active_total}
          </span>
          <span className="text-[11px] text-slate-400 truncate">
            across {overview.total_devices} devices
          </span>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono tabular-nums">
          <span className="px-1.5 py-0.5 rounded bg-rose-500/10 text-rose-300 border border-rose-500/20">
            {overview.alerts.critical} CRIT
          </span>
          <span className="px-1.5 py-0.5 rounded bg-amber-500/10 text-amber-300 border border-amber-500/20">
            {overview.alerts.warning} WARN
          </span>
        </div>
      </button>

      {/* 4. Fleet CPU & Memory */}
      <div className="min-w-0 h-full p-4 rounded-xl bg-[#0f1623] border border-slate-800/90 flex flex-col justify-between gap-2">
        <div className="flex items-center justify-between gap-2 text-[11px] font-medium text-slate-400 uppercase tracking-wider">
          <span className="truncate">CPU / Memory</span>
          <Cpu className="w-3.5 h-3.5 text-sky-400 shrink-0" />
        </div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-1">
          <div className="whitespace-nowrap">
            <span className="text-2xl font-bold font-mono tabular-nums text-slate-50">
              {formatPercent(overview.avg_cpu_5s)}
            </span>
            <span className="ml-1 text-[10px] font-mono text-slate-400">CPU</span>
          </div>
          <div className="text-right whitespace-nowrap">
            <span className="text-sm font-semibold font-mono tabular-nums text-cyan-300">
              {formatPercent(overview.avg_memory_pct)}
            </span>
            <span className="ml-1 text-[10px] font-mono text-slate-400">MEM</span>
          </div>
        </div>
        <div className="text-[11px] text-slate-500 font-mono truncate">
          Mean across reachable nodes
        </div>
      </div>

      {/* 5. Aggregate Network Traffic */}
      <div className="min-w-0 h-full p-4 rounded-xl bg-[#0f1623] border border-slate-800/90 flex flex-col justify-between gap-2">
        <div className="flex items-center justify-between gap-2 text-[11px] font-medium text-slate-400 uppercase tracking-wider">
          <span className="truncate">Aggregate Traffic</span>
          <ArrowDownUp className="w-3.5 h-3.5 text-cyan-400 shrink-0" />
        </div>
        <div className="space-y-1 font-mono tabular-nums">
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-[11px] text-slate-400">RX</span>
            <span className="text-sm font-bold text-sky-300 truncate">
              {formatBps(overview.total_rx_bps)}
            </span>
          </div>
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-[11px] text-slate-400">TX</span>
            <span className="text-sm font-bold text-emerald-300 truncate">
              {formatBps(overview.total_tx_bps)}
            </span>
          </div>
        </div>
        <div className="text-[11px] text-slate-500 font-mono truncate">
          Interface throughput sum
        </div>
      </div>

      {/* 6. Latency & Packet Loss */}
      <div className="min-w-0 h-full p-4 rounded-xl bg-[#0f1623] border border-slate-800/90 flex flex-col justify-between gap-2">
        <div className="flex items-center justify-between gap-2 text-[11px] font-medium text-slate-400 uppercase tracking-wider">
          <span className="truncate">Latency / Loss</span>
          <Gauge className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
        </div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-1">
          <span className="text-2xl font-bold font-mono tabular-nums text-slate-50 whitespace-nowrap">
            {formatLatency(overview.avg_latency_ms)}
          </span>
          <span
            className={`text-xs font-mono tabular-nums font-semibold whitespace-nowrap ${
              (overview.avg_packet_loss_pct ?? 0) > 5
                ? 'text-rose-400'
                : 'text-emerald-400'
            }`}
          >
            {formatPercent(overview.avg_packet_loss_pct)} loss
          </span>
        </div>
        <div className="flex items-center gap-1.5 text-[11px] font-mono text-slate-500 min-w-0">
          <Activity className="w-3 h-3 text-slate-500 shrink-0" />
          <span className="truncate">ICMP RTT fleet average</span>
        </div>
      </div>
    </div>
  );
}
