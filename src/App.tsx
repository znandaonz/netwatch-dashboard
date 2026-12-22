/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import {useCallback, useEffect, useMemo, useState} from 'react';
import {nocApi} from './api/client';
import {DeviceDetailDrawer} from './components/dashboard/DeviceDetailDrawer';
import type {StatusFilter} from './components/dashboard/DeviceStatusPanel';
import {Sidebar} from './components/layout/Sidebar';
import {TopBar} from './components/layout/TopBar';
import {ApiErrorBanner} from './components/ui/EmptyState';
import {AlertsPage} from './pages/AlertsPage';
import {AnalyticsPage} from './pages/AnalyticsPage';
import {DevicesPage} from './pages/DevicesPage';
import {OverviewPage} from './pages/OverviewPage';
import {TopologyPreviewPage} from './pages/TopologyPreviewPage';
import type {
  DevicePoll,
  FleetHistoryPoint,
  FleetOverview,
  NavSection,
  NocAlert,
  NocEvent,
  TimeRangeKey,
  TopologyResponse,
} from './types/noc';

export default function App() {
  const [activeSection, setActiveSection] = useState<NavSection>('overview');
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const [overview, setOverview] = useState<FleetOverview | null>(null);
  const [devices, setDevices] = useState<DevicePoll[]>([]);
  const [fleetHistory, setFleetHistory] = useState<FleetHistoryPoint[]>([]);
  const [alerts, setAlerts] = useState<NocAlert[]>([]);
  const [events, setEvents] = useState<NocEvent[]>([]);
  const [topology, setTopology] = useState<TopologyResponse | null>(null);

  const [timeRange, setTimeRange] = useState<TimeRangeKey>('1h');
  const [statusFilter, setStatusFilter] = useState<StatusFilter>('all');
  const [searchQuery, setSearchQuery] = useState('');
  const [inspectedDevice, setInspectedDevice] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isPollingNow, setIsPollingNow] = useState(false);
  const [apiError, setApiError] = useState<string | null>(null);
  const [countdown, setCountdown] = useState(10);

  const refreshAll = useCallback(async (range: TimeRangeKey) => {
    try {
      const [ov, devs, hist, alts, evs, topo] = await Promise.all([
        nocApi.getOverview(),
        nocApi.getDevicesLatest(),
        nocApi.getFleetHistory(range, 120),
        nocApi.getAlerts('all', 'all'),
        nocApi.getEvents(40),
        nocApi.getTopology(),
      ]);
      setOverview(ov);
      setDevices(devs);
      setFleetHistory(hist);
      setAlerts(alts);
      setEvents(evs);
      setTopology(topo);
      setApiError(null);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Unable to connect to Flask API';
      setApiError(`Backend communication error: ${msg}`);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshAll(timeRange);
  }, [timeRange, refreshAll]);

  useEffect(() => {
    const timer = window.setInterval(() => {
      setCountdown((prev) => {
        if (prev <= 1) {
          void refreshAll(timeRange);
          return 10;
        }
        return prev - 1;
      });
    }, 1000);
    return () => window.clearInterval(timer);
  }, [timeRange, refreshAll]);

  const handlePollNow = async () => {
    setIsPollingNow(true);
    try {
      await nocApi.triggerFleetPoll();
      await refreshAll(timeRange);
      setCountdown(10);
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Poll trigger failed';
      setApiError(`Poll failed: ${msg}`);
    } finally {
      setIsPollingNow(false);
    }
  };

  const handleAcknowledgeAlert = async (id: number) => {
    try {
      await nocApi.acknowledgeAlert(id);
      await refreshAll(timeRange);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : 'Failed to acknowledge alert');
    }
  };

  const handleResolveAlert = async (id: number) => {
    try {
      await nocApi.resolveAlert(id);
      await refreshAll(timeRange);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : 'Failed to resolve alert');
    }
  };

  const filteredDevices = useMemo(() => {
    return devices.filter((device) => {
      if (statusFilter === 'up' && device.reachable !== true) return false;
      if (statusFilter === 'down' && device.reachable !== false) return false;
      if (searchQuery.trim()) {
        const q = searchQuery.trim().toLowerCase();
        return (
          device.device_name.toLowerCase().includes(q) ||
          device.device_ip.toLowerCase().includes(q) ||
          (device.model ?? '').toLowerCase().includes(q)
        );
      }
      return true;
    });
  }, [devices, statusFilter, searchQuery]);

  return (
    <div className="min-h-screen bg-noc-black text-white font-sans flex">
      <Sidebar
        activeSection={activeSection}
        onSelectSection={setActiveSection}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((c) => !c)}
        mobileOpen={mobileMenuOpen}
        onCloseMobile={() => setMobileMenuOpen(false)}
        overview={overview}
        apiConnected={apiError === null}
      />

      <div className="flex-1 min-w-0 flex flex-col">
        <TopBar
          activeSection={activeSection}
          searchQuery={searchQuery}
          onSearchChange={setSearchQuery}
          countdown={countdown}
          isPollingNow={isPollingNow}
          onPollNow={handlePollNow}
          onOpenMobileMenu={() => setMobileMenuOpen(true)}
          overview={overview}
        />

        <main className="flex-1 px-3 sm:px-6 py-5 sm:py-8 max-w-[1408px] w-full mx-auto space-y-6 sm:space-y-8">
          {apiError && (
            <ApiErrorBanner
              message={apiError}
              onRetry={() => void refreshAll(timeRange)}
            />
          )}

          {activeSection === 'overview' && (
            <OverviewPage
              overview={overview}
              devices={filteredDevices}
              fleetHistory={fleetHistory}
              alerts={alerts}
              events={events}
              timeRange={timeRange}
              onTimeRangeChange={setTimeRange}
              statusFilter={statusFilter}
              onStatusFilterChange={setStatusFilter}
              selectedDevice={inspectedDevice}
              onSelectDevice={setInspectedDevice}
              onAcknowledgeAlert={handleAcknowledgeAlert}
              onResolveAlert={handleResolveAlert}
              onOpenAlertsPage={() => setActiveSection('alerts')}
              isLoading={isLoading}
            />
          )}

          {activeSection === 'devices' && (
            <DevicesPage
              devices={filteredDevices}
              inventoryDevices={devices}
              selectedDevice={inspectedDevice}
              onSelectDevice={setInspectedDevice}
              statusFilter={statusFilter}
              onStatusFilterChange={setStatusFilter}
              isLoading={isLoading}
              onInventoryChanged={() => refreshAll(timeRange)}
              onDeviceArchived={(name) => setInspectedDevice((current) => current === name ? null : current)}
            />
          )}

          {activeSection === 'topology' && (
            <TopologyPreviewPage
              topology={topology}
              onSelectDevice={setInspectedDevice}
              onTopologyChanged={() => refreshAll(timeRange)}
            />
          )}

          {activeSection === 'analytics' && (
            <AnalyticsPage
              devices={devices}
              initialDevice={inspectedDevice ?? devices[0]?.device_name ?? null}
            />
          )}

          {activeSection === 'alerts' && (
            <AlertsPage
              alerts={alerts}
              events={events}
              onAcknowledgeAlert={handleAcknowledgeAlert}
              onResolveAlert={handleResolveAlert}
              onSelectDevice={setInspectedDevice}
            />
          )}
        </main>
      </div>

      <DeviceDetailDrawer
        deviceName={inspectedDevice}
        onClose={() => setInspectedDevice(null)}
        onAfterDevicePoll={() => void refreshAll(timeRange)}
      />
    </div>
  );
}
