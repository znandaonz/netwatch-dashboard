/**
 * Typed REST API client communicating with the unified Python/Flask backend.
 */

import type {
  DeleteTopologyLinkResponse,
  DeviceDetailResponse,
  DeviceDiagnosticsResponse,
  DevicePoll,
  FleetHistoryPoint,
  FleetOverview,
  ManualTopologyLinkInput,
  NocAlert,
  NocEvent,
  TimeRangeKey,
  TopologyLink,
  TopologyResponse,
} from '../types/noc';

export const TIME_RANGE_MINUTES: Record<TimeRangeKey, number> = {
  '15m': 15,
  '1h': 60,
  '6h': 360,
  '24h': 1440,
};

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init);
  if (!response.ok) {
    let detail = `HTTP ${response.status}`;
    try {
      const payload = (await response.json()) as {error?: string};
      if (payload.error) detail = payload.error;
    } catch {
      // Ignore non-JSON error body
    }
    throw new Error(detail);
  }
  return (await response.json()) as T;
}

export const nocApi = {
  getOverview: () => requestJson<FleetOverview>('/api/overview'),

  getDevicesLatest: () => requestJson<DevicePoll[]>('/api/devices/latest'),

  getDeviceDetail: (deviceName: string) =>
    requestJson<DeviceDetailResponse>(`/api/devices/${encodeURIComponent(deviceName)}`),

  getDeviceHistory: (deviceName: string, range: TimeRangeKey, limit = 120) => {
    const minutes = TIME_RANGE_MINUTES[range];
    return requestJson<DevicePoll[]>(
      `/api/history/${encodeURIComponent(deviceName)}?minutes=${minutes}&limit=${limit}`,
    );
  },

  getFleetHistory: (range: TimeRangeKey, limit = 120) => {
    const minutes = TIME_RANGE_MINUTES[range];
    return requestJson<FleetHistoryPoint[]>(
      `/api/history/fleet?minutes=${minutes}&limit=${limit}`,
    );
  },

  getTopology: () => requestJson<TopologyResponse>('/api/topology'),

  createTopologyLink: (payload: ManualTopologyLinkInput) =>
    requestJson<TopologyLink>('/api/topology/links', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify(payload),
    }),

  deleteTopologyLink: (linkId: number) =>
    requestJson<DeleteTopologyLinkResponse>(`/api/topology/links/${linkId}`, {
      method: 'DELETE',
    }),

  getAlerts: (status = 'all', severity = 'all') =>
    requestJson<NocAlert[]>(
      `/api/alerts?status=${encodeURIComponent(status)}&severity=${encodeURIComponent(severity)}&limit=100`,
    ),

  acknowledgeAlert: (alertId: number, actor = 'noc-operator') =>
    requestJson<NocAlert>(`/api/alerts/${alertId}/acknowledge`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({actor}),
    }),

  resolveAlert: (alertId: number, actor = 'noc-operator') =>
    requestJson<NocAlert>(`/api/alerts/${alertId}/resolve`, {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({actor}),
    }),

  getEvents: (limit = 30) => requestJson<NocEvent[]>(`/api/events?limit=${limit}`),

  triggerFleetPoll: () =>
    requestJson<{
      status: string;
      polled?: number;
      attempted?: number;
      completed?: number;
      partial?: number;
      failed?: number;
      online?: number;
      offline?: number;
      duration_ms?: number;
    }>('/api/poll', {method: 'POST'}),

  triggerDevicePoll: (deviceName: string) =>
    requestJson<DevicePoll>(`/api/devices/${encodeURIComponent(deviceName)}/poll`, {
      method: 'POST',
    }),

  runDeviceDiagnostics: (deviceName: string) =>
    requestJson<DeviceDiagnosticsResponse>(
      `/api/devices/${encodeURIComponent(deviceName)}/diagnostics`,
      {method: 'POST'},
    ),
};
