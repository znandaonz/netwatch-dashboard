import {AlertTriangle, Check, CheckCheck} from 'lucide-react';
import type {NocAlert} from '../../types/noc';
import {formatRelativeTime} from '../../utils/format';
import {Card, CardHeader} from '../ui/Card';
import {DataSourceBadge} from '../ui/DataSourceBadge';
import {EmptyState} from '../ui/EmptyState';
import {AlertStatusBadge, SeverityBadge} from '../ui/StatusBadge';

interface AlertsSummaryPanelProps {
  alerts: NocAlert[];
  onAcknowledge: (id: number) => void;
  onResolve: (id: number) => void;
  onSelectDevice?: (deviceName: string) => void;
  onViewAll?: () => void;
  compact?: boolean;
}

export function AlertsSummaryPanel({
  alerts,
  onAcknowledge,
  onResolve,
  onSelectDevice,
  onViewAll,
  compact = true,
}: AlertsSummaryPanelProps) {
  const visible = compact ? alerts.slice(0, 6) : alerts;

  return (
    <Card>
      <CardHeader
        title="Active & Recent Alerts"
        subtitle={`${alerts.filter((a) => a.status === 'active').length} unacknowledged`}
        icon={<AlertTriangle className="w-4 h-4 text-amber-400" />}
        right={
          onViewAll && (
            <button
              type="button"
              onClick={onViewAll}
              className="text-xs font-medium text-sky-400 hover:text-sky-300 transition-colors cursor-pointer"
            >
              View all
            </button>
          )
        }
      />

      <div className="p-4 space-y-2.5">
        {visible.length === 0 ? (
          <EmptyState
            title="No active alerts"
            description="All monitored devices are operating within configured CPU, memory, latency, and availability thresholds."
          />
        ) : (
          visible.map((alert) => (
            <div
              key={alert.id}
              className="p-3.5 rounded-lg bg-[#131c2e]/70 border border-slate-800/80 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
            >
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <SeverityBadge severity={alert.severity} />
                  <AlertStatusBadge status={alert.status} />
                  <DataSourceBadge source={alert.data_source} compact />
                  <button
                    type="button"
                    onClick={() => onSelectDevice?.(alert.device_name)}
                    className="text-xs font-mono font-semibold text-sky-300 hover:underline cursor-pointer"
                  >
                    {alert.device_name}
                  </button>
                  <span className="text-[11px] font-mono text-slate-500">
                    {formatRelativeTime(alert.triggered_at)}
                  </span>
                </div>
                <p className="text-xs font-medium text-slate-100">{alert.title}</p>
                <p className="text-[11px] font-mono text-slate-400 break-words">
                  {alert.message}
                </p>
              </div>

              {alert.status !== 'resolved' && (
                <div className="flex items-center gap-1.5 shrink-0">
                  {alert.status === 'active' && (
                    <button
                      type="button"
                      onClick={() => onAcknowledge(alert.id)}
                      className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-slate-700 bg-slate-800/70 hover:bg-slate-700 text-[11px] font-medium text-slate-200 transition-colors cursor-pointer"
                    >
                      <Check className="w-3 h-3 text-sky-400" />
                      Ack
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => onResolve(alert.id)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border border-emerald-500/30 bg-emerald-500/10 hover:bg-emerald-500/20 text-[11px] font-medium text-emerald-300 transition-colors cursor-pointer"
                  >
                    <CheckCheck className="w-3 h-3" />
                    Resolve
                  </button>
                </div>
              )}
            </div>
          ))
        )}
      </div>
    </Card>
  );
}
