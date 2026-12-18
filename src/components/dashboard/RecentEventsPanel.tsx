import {Terminal} from 'lucide-react';
import type {NocEvent} from '../../types/noc';
import {formatRelativeTime, formatTimestamp} from '../../utils/format';
import {Card, CardHeader} from '../ui/Card';
import {DataSourceBadge} from '../ui/DataSourceBadge';
import {EmptyState} from '../ui/EmptyState';

interface RecentEventsPanelProps {
  events: NocEvent[];
  onSelectDevice?: (deviceName: string) => void;
  compact?: boolean;
}

export function RecentEventsPanel({
  events,
  onSelectDevice,
  compact = true,
}: RecentEventsPanelProps) {
  const visible = compact ? events.slice(0, 8) : events;

  return (
    <Card>
      <CardHeader
        title="Recent Network Events"
        subtitle="State transitions, incident triggers & recovery audit"
        icon={<Terminal className="w-4 h-4" />}
      />

      <div className="p-4">
        {visible.length === 0 ? (
          <EmptyState
            title="No recent events"
            description="Network state transitions, manual polls, and alert recoveries will appear here."
          />
        ) : (
          <div className="space-y-3">
            {visible.map((ev) => {
              const dotColor =
                ev.severity === 'critical'
                  ? 'bg-rose-400'
                  : ev.severity === 'warning'
                    ? 'bg-amber-400'
                    : 'bg-sky-400';

              return (
                <div
                  key={ev.id}
                  className="flex items-start gap-3 pb-3 border-b border-slate-800/60 last:border-b-0 last:pb-0"
                >
                  <span className={`w-2 h-2 rounded-full mt-1.5 shrink-0 ${dotColor}`} />
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2 min-w-0">
                        {ev.device_name && (
                          <button
                            type="button"
                            onClick={() => onSelectDevice?.(ev.device_name!)}
                            className="text-xs font-mono font-semibold text-sky-300 hover:underline cursor-pointer"
                          >
                            {ev.device_name}
                          </button>
                        )}
                        <span className="text-[10px] font-mono uppercase px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-400">
                          {ev.event_type}
                        </span>
                        <DataSourceBadge source={ev.data_source} compact />
                      </div>
                      <span
                        title={formatTimestamp(ev.timestamp)}
                        className="text-[11px] font-mono text-slate-500 shrink-0"
                      >
                        {formatRelativeTime(ev.timestamp)}
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 mt-1 break-words">{ev.message}</p>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </Card>
  );
}
