import {useMemo, useState} from 'react';
import {AlertsSummaryPanel} from '../components/dashboard/AlertsSummaryPanel';
import {RecentEventsPanel} from '../components/dashboard/RecentEventsPanel';
import type {NocAlert, NocEvent} from '../types/noc';

interface AlertsPageProps {
  alerts: NocAlert[];
  events: NocEvent[];
  onAcknowledgeAlert: (id: number) => void;
  onResolveAlert: (id: number) => void;
  onSelectDevice: (deviceName: string) => void;
}

export function AlertsPage({
  alerts,
  events,
  onAcknowledgeAlert,
  onResolveAlert,
  onSelectDevice,
}: AlertsPageProps) {
  const [statusFilter, setStatusFilter] = useState<'all' | 'active' | 'acknowledged' | 'resolved'>('all');
  const [severityFilter, setSeverityFilter] = useState<'all' | 'critical' | 'warning' | 'info'>('all');

  const filteredAlerts = useMemo(() => {
    return alerts.filter((a) => {
      if (statusFilter !== 'all' && a.status !== statusFilter) return false;
      if (severityFilter !== 'all' && a.severity !== severityFilter) return false;
      return true;
    });
  }, [alerts, statusFilter, severityFilter]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-[#0f1623] border border-slate-800/90">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-slate-400 font-medium mr-1">Status:</span>
          {(['all', 'active', 'acknowledged', 'resolved'] as const).map((st) => (
            <button
              key={st}
              type="button"
              onClick={() => setStatusFilter(st)}
              className={`px-2.5 py-1 rounded-md text-xs font-mono uppercase transition-colors cursor-pointer ${
                statusFilter === st
                  ? 'bg-slate-800 text-sky-300 border border-slate-700'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}
            >
              {st}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs text-slate-400 font-medium mr-1">Severity:</span>
          {(['all', 'critical', 'warning', 'info'] as const).map((sev) => (
            <button
              key={sev}
              type="button"
              onClick={() => setSeverityFilter(sev)}
              className={`px-2.5 py-1 rounded-md text-xs font-mono uppercase transition-colors cursor-pointer ${
                severityFilter === sev
                  ? 'bg-slate-800 text-sky-300 border border-slate-700'
                  : 'text-slate-400 hover:text-slate-200 border border-transparent'
              }`}
            >
              {sev}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <AlertsSummaryPanel
          alerts={filteredAlerts}
          onAcknowledge={onAcknowledgeAlert}
          onResolve={onResolveAlert}
          onSelectDevice={onSelectDevice}
          compact={false}
        />
        <RecentEventsPanel
          events={events}
          onSelectDevice={onSelectDevice}
          compact={false}
        />
      </div>
    </div>
  );
}
