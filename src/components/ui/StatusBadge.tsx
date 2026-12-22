interface ReachabilityBadgeProps {
  reachable: boolean | null;
}

export function ReachabilityBadge({reachable}: ReachabilityBadgeProps) {
  const state = reachable === true ? 'online' : reachable === false ? 'offline' : 'unknown';
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-1 rounded-sm text-[11px] font-bold border shrink-0 ${
        state === 'online'
          ? 'bg-nvidia/10 text-nvidia border-nvidia/40'
          : state === 'offline'
            ? 'bg-rose-950/40 text-rose-200 border-rose-500/50'
            : 'bg-white/5 text-noc-muted border-white/20'
      }`}
    >
      <span
        className={`w-1.5 h-1.5 rounded-full ${
          state === 'online' ? 'bg-nvidia' : state === 'offline' ? 'bg-rose-400' : 'bg-noc-muted'
        }`}
      />
      {state === 'online' ? 'ONLINE' : state === 'offline' ? 'OFFLINE' : 'UNKNOWN'}
    </span>
  );
}

interface SeverityBadgeProps {
  severity: 'critical' | 'warning' | 'info';
}

export function SeverityBadge({severity}: SeverityBadgeProps) {
  const styles =
    severity === 'critical'
      ? 'bg-rose-950/50 text-rose-200 border-rose-500/50'
      : severity === 'warning'
        ? 'bg-amber-950/50 text-amber-200 border-amber-500/50'
        : 'bg-white/5 text-noc-muted border-white/20';

  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-mono font-semibold uppercase tracking-wider border shrink-0 ${styles}`}
    >
      {severity}
    </span>
  );
}

interface AlertStatusBadgeProps {
  status: 'active' | 'acknowledged' | 'resolved';
}

export function AlertStatusBadge({status}: AlertStatusBadgeProps) {
  const styles =
    status === 'active'
      ? 'bg-rose-950/40 text-rose-200 border-rose-500/50'
      : status === 'acknowledged'
        ? 'bg-amber-950/40 text-amber-200 border-amber-500/50'
        : 'bg-white/5 text-noc-muted border-white/20';

  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-mono uppercase tracking-wider border shrink-0 ${styles}`}
    >
      {status}
    </span>
  );
}
