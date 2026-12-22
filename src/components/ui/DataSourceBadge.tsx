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
        className="inline-flex items-center gap-1.5 px-2 py-1 rounded-sm border border-white/20 bg-white/5 text-[10px] font-bold uppercase tracking-wider text-noc-muted shrink-0"
      >
      <span className="w-1.5 h-1.5 rounded-full bg-noc-muted" />
        {compact ? 'SIM' : 'SIMULATED'}
      </span>
    );
  }

  if (source === 'system') {
    return (
      <span className="inline-flex items-center gap-1 px-2 py-1 rounded-sm border border-white/20 bg-white/5 text-[10px] font-bold uppercase tracking-wider text-noc-muted shrink-0">
        SYS
      </span>
    );
  }

  return (
    <span
      title="Real telemetry collected via ICMP / Netmiko SSH / SNMP"
      className="inline-flex items-center gap-1.5 px-2 py-1 rounded-sm border border-nvidia/50 bg-nvidia/10 text-[10px] font-bold uppercase tracking-wider text-nvidia shrink-0"
    >
      <span className="w-1.5 h-1.5 rounded-full bg-nvidia" />
      LIVE
    </span>
  );
}
