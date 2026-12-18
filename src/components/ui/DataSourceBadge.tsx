import type {DataSource} from '../../types/noc';

interface DataSourceBadgeProps {
  source?: DataSource | null;
  compact?: boolean;
}

export function DataSourceBadge({source = 'live', compact = false}: DataSourceBadgeProps) {
  if (source === 'simulated') {
    return (
      <span
        title="Simulated telemetry for development/demo — not from a live physical device"
        className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded border border-amber-500/30 bg-amber-500/10 text-[10px] font-mono font-semibold uppercase tracking-wider text-amber-300 shrink-0"
      >
        <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
        {compact ? 'SIM' : 'SIMULATED'}
      </span>
    );
  }

  if (source === 'system') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-slate-700 bg-slate-800/70 text-[10px] font-mono font-medium uppercase tracking-wider text-slate-300 shrink-0">
        SYS
      </span>
    );
  }

  return (
    <span
      title="Real telemetry collected via ICMP / Netmiko SSH / SNMP"
      className="inline-flex items-center gap-1.5 px-2 py-0.5 rounded border border-emerald-500/30 bg-emerald-500/10 text-[10px] font-mono font-semibold uppercase tracking-wider text-emerald-300 shrink-0"
    >
      <span className="w-1.5 h-1.5 rounded-full bg-emerald-400" />
      LIVE
    </span>
  );
}
