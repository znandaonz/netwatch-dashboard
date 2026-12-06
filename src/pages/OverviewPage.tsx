import {AlertsSummaryPanel} from '../components/dashboard/AlertsSummaryPanel';
import {DeviceStatusPanel, type StatusFilter} from '../components/dashboard/DeviceStatusPanel';
import {FleetChartsSection} from '../components/dashboard/FleetChartsSection';
import {OverviewKPIs} from '../components/dashboard/OverviewKPIs';
import {RecentEventsPanel} from '../components/dashboard/RecentEventsPanel';
import type {
  DevicePoll,
  FleetHistoryPoint,
  FleetOverview,
  NocAlert,
  NocEvent,
  TimeRangeKey,
} from '../types/noc';

interface OverviewPageProps {
  overview: FleetOverview | null;
  devices: DevicePoll[];
  fleetHistory: FleetHistoryPoint[];
  alerts: NocAlert[];
  events: NocEvent[];
  timeRange: TimeRangeKey;
  onTimeRangeChange: (next: TimeRangeKey) => void;
  statusFilter: StatusFilter;
  onStatusFilterChange: (next: StatusFilter) => void;
  selectedDevice: string | null;
  onSelectDevice: (name: string) => void;
  onAcknowledgeAlert: (id: number) => void;
  onResolveAlert: (id: number) => void;
  onOpenAlertsPage: () => void;
  isLoading: boolean;
}

export function OverviewPage({
  overview,
  devices,
  fleetHistory,
  alerts,
  events,
  timeRange,
  onTimeRangeChange,
  statusFilter,
  onStatusFilterChange,
  selectedDevice,
  onSelectDevice,
  onAcknowledgeAlert,
  onResolveAlert,
  onOpenAlertsPage,
  isLoading,
}: OverviewPageProps) {
  return (
    <div className="space-y-6">
      <OverviewKPIs
        overview={overview}
        isLoading={isLoading}
        onOpenAlerts={onOpenAlertsPage}
      />

      <FleetChartsSection
        history={fleetHistory}
        timeRange={timeRange}
        onTimeRangeChange={onTimeRangeChange}
        isLoading={isLoading}
      />

      <DeviceStatusPanel
        devices={devices}
        selectedDevice={selectedDevice}
        onSelectDevice={onSelectDevice}
        filter={statusFilter}
        onFilterChange={onStatusFilterChange}
        isLoading={isLoading}
      />

      <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
        <AlertsSummaryPanel
          alerts={alerts}
          onAcknowledge={onAcknowledgeAlert}
          onResolve={onResolveAlert}
          onSelectDevice={onSelectDevice}
          onViewAll={onOpenAlertsPage}
          compact
        />
        <RecentEventsPanel
          events={events}
          onSelectDevice={onSelectDevice}
          compact
        />
      </div>
    </div>
  );
}
