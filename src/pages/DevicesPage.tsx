import {DeviceStatusPanel, type StatusFilter} from '../components/dashboard/DeviceStatusPanel';
import type {DevicePoll} from '../types/noc';

interface DevicesPageProps {
  devices: DevicePoll[];
  selectedDevice: string | null;
  onSelectDevice: (name: string) => void;
  statusFilter: StatusFilter;
  onStatusFilterChange: (next: StatusFilter) => void;
  isLoading: boolean;
}

export function DevicesPage({
  devices,
  selectedDevice,
  onSelectDevice,
  statusFilter,
  onStatusFilterChange,
  isLoading,
}: DevicesPageProps) {
  return (
    <div className="space-y-6">
      <DeviceStatusPanel
        devices={devices}
        selectedDevice={selectedDevice}
        onSelectDevice={onSelectDevice}
        filter={statusFilter}
        onFilterChange={onStatusFilterChange}
        isLoading={isLoading}
      />
    </div>
  );
}
