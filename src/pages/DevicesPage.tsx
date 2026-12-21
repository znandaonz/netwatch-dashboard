import {DeviceStatusPanel, type StatusFilter} from '../components/dashboard/DeviceStatusPanel';
import {DeviceManagementPanel} from '../components/dashboard/DeviceManagementPanel';
import type {DevicePoll} from '../types/noc';

interface DevicesPageProps {
  devices: DevicePoll[];
  inventoryDevices: DevicePoll[];
  selectedDevice: string | null;
  onSelectDevice: (name: string) => void;
  statusFilter: StatusFilter;
  onStatusFilterChange: (next: StatusFilter) => void;
  isLoading: boolean;
  onInventoryChanged: () => Promise<void>;
  onDeviceArchived: (name: string) => void;
}

export function DevicesPage({
  devices,
  inventoryDevices,
  selectedDevice,
  onSelectDevice,
  statusFilter,
  onStatusFilterChange,
  isLoading,
  onInventoryChanged,
  onDeviceArchived,
}: DevicesPageProps) {
  return (
    <div className="space-y-6">
      <DeviceManagementPanel
        devices={inventoryDevices}
        onChanged={onInventoryChanged}
        onArchived={onDeviceArchived}
      />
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
