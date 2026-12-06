interface ReachabilityBadgeProps {
  reachable: boolean | null;
}

export function ReachabilityBadge({reachable}: ReachabilityBadgeProps) {
  const state = reachable === true ? 'online' : reachable === false ? 'offline' : 'unknown';
  return (
    <span
      className={`inline-flex items-center gap-1.5 px-2 py-0.5 rounded-md text-[11px] font-mono font-medium border shrink-0 ${
        state === 'online'
          ? 'bg-emerald-500/10 text-emerald-300 border-emerald-500/25'
          : state === 'offline'
            ? 'bg-rose-500/10 text-rose-300 border-rose-500/25'
            : 'bg-slate-500/10 text-slate-300 border-slate-500/25'
      }`}
    >
      <span
        className={`w-1.5 h-1.5 rounded-full ${
          state === 'online' ? 'bg-emerald-400' : state === 'offline' ? 'bg-rose-400' : 'bg-slate-400'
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
      ? 'bg-rose-500/15 text-rose-300 border-rose-500/30'
      : severity === 'warning'
        ? 'bg-amber-500/15 text-amber-300 border-amber-500/30'
        : 'bg-sky-500/15 text-sky-300 border-sky-500/30';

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
      ? 'bg-rose-500/10 text-rose-300 border-rose-500/25'
      : status === 'acknowledged'
        ? 'bg-sky-500/10 text-sky-300 border-sky-500/25'
        : 'bg-emerald-500/10 text-emerald-300 border-emerald-500/25';

  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded text-[10px] font-mono uppercase tracking-wider border shrink-0 ${styles}`}
    >
      {status}
    </span>
  );
}
