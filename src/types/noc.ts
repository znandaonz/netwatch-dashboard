/**
 * Shared TypeScript contracts matching the Python/Flask Phase 1 API responses.
 */

export type DataSource = 'live' | 'simulated' | 'system';

export type NavSection = 'overview' | 'devices' | 'topology' | 'analytics' | 'alerts';

export type TimeRangeKey = '15m' | '1h' | '6h' | '24h';

export interface FleetOverview {
  health_score: number | null;
  total_devices: number;
  online_devices: number;
  offline_devices: number;
  unknown_devices: number;
  availability_pct: number | null;
  fresh_devices?: number;
  stale_devices?: number;
  live_devices: number;
  simulated_devices: number;
  global_simulate_polling: boolean;
  poll_interval_seconds: number;
  is_polling: boolean;
  alerts: {
    active_total: number;
    critical: number;
    warning: number;
    info: number;
  };
  avg_cpu_5s: number | null;
  avg_memory_pct: number | null;
  avg_latency_ms: number | null;
  avg_packet_loss_pct: number | null;
  total_rx_bps: number;
  total_tx_bps: number;
}

export interface DevicePoll {
  id?: number;
  device_name: string;
  device_ip: string;
  role?: string;
  vendor?: string | null;
  model?: string | null;
  os_version?: string | null;
  device_type?: string;
  poll_mode?: string;
  enabled?: boolean;
  archived?: boolean;
  timestamp: string | null;
  reachable: boolean | null;
  execution_status?: 'completed' | 'partial' | 'failed';
  freshness_status?: 'fresh' | 'stale' | 'unknown';
  last_successful_poll_timestamp?: string | null;
  last_attempt_timestamp?: string | null;
  latest_attempt_execution_status?: 'completed' | 'partial' | 'failed' | null;
  latest_attempt_failure_category?: string | null;
  poll_interval_seconds?: number;
  failure_category?: string | null;
  data_source?: DataSource;
  collector_used?: string | null;
  icmp_reachable?: boolean | null;
  ssh_reachable?: boolean | null;
  snmp_reachable?: boolean | null;
  latency_ms?: number | null;
  latency_min_ms?: number | null;
  latency_max_ms?: number | null;
  jitter_ms?: number | null;
  packet_loss_pct?: number | null;
  cpu_5s: number | null;
  cpu_1m: number | null;
  cpu_5m: number | null;
  memory_used_mb?: number | null;
  memory_total_mb?: number | null;
  memory_pct?: number | null;
  interfaces_up: number | null;
  interfaces_down: number | null;
  rx_bps?: number | null;
  tx_bps?: number | null;
  uptime: string | null;
  error: string | null;
  poll_duration_ms?: number | null;
}

export interface FleetHistoryPoint {
  timestamp: string;
  sample_count: number;
  online_samples: number;
  avg_cpu_5s: number | null;
  avg_memory_pct: number | null;
  avg_latency_ms: number | null;
  avg_packet_loss_pct: number | null;
  total_rx_bps: number;
  total_tx_bps: number;
  live_samples: number;
  simulated_samples: number;
}

export interface DeviceInterface {
  id: number;
  device_name: string;
  name: string;
  description: string | null;
  ip_address: string | null;
  mac_address: string | null;
  admin_status: string;
  oper_status: string;
  speed_mbps: number | null;
  rx_bps: number | null;
  tx_bps: number | null;
  in_errors: number;
  out_errors: number;
  in_discards: number;
  out_discards: number;
  data_source: DataSource;
  updated_at: string;
  freshness_status?: 'fresh' | 'stale' | 'unknown';
  observation_age_seconds?: number;
}

export interface TopologyNode {
  id: string;
  ip: string | null;
  role: string;
  vendor: string | null;
  model: string | null;
  reachable: boolean | null;
  freshness_status?: 'fresh' | 'stale' | 'unknown';
  cpu_5s?: number | null;
  latency_ms?: number | null;
  interfaces_up?: number;
  interfaces_down?: number;
  data_source: DataSource;
  managed: boolean;
}

export interface TopologyLink {
  id: number;
  source_device: string;
  source_interface: string;
  target_device: string;
  target_interface: string;
  target_ip: string | null;
  target_platform: string | null;
  protocol: string;
  status: string;
  data_source: DataSource;
  last_seen: string;
  freshness_status?: 'fresh' | 'stale' | 'unknown' | 'manual';
  observation_age_seconds?: number;
}

export interface TopologyResponse {
  nodes: TopologyNode[];
  links: TopologyLink[];
  summary: {
    node_count: number;
    link_count: number;
    live_links: number;
    simulated_links: number;
  };
}

export type DiagnosticStatus = 'pass' | 'fail' | 'warn';

export interface DiagnosticCheck {
  layer: string;
  status: DiagnosticStatus;
  latency_ms: number | null;
  detail: string;
}

export interface DeviceDiagnosticsResponse {
  device_name: string;
  device_ip: string;
  timestamp: string;
  overall: 'healthy' | 'degraded' | 'unreachable';
  checks: DiagnosticCheck[];
}

export interface ManualTopologyLinkInput {
  source_device: string;
  source_interface: string;
  target_device: string;
  target_interface: string;
  target_ip?: string | null;
  target_platform?: string | null;
  status?: 'up' | 'down';
}

export interface DeleteTopologyLinkResponse {
  status: 'deleted';
  link_id: number;
}

export interface NocAlert {
  id: number;
  device_name: string;
  rule_key: string;
  severity: 'critical' | 'warning' | 'info';
  category: string;
  title: string;
  message: string;
  metric_value: number | null;
  threshold_value: number | null;
  status: 'active' | 'acknowledged' | 'resolved';
  data_source: DataSource;
  triggered_at: string;
  last_seen_at: string;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  resolved_at: string | null;
}

export interface NocEvent {
  id: number;
  timestamp: string;
  device_name: string | null;
  severity: 'critical' | 'warning' | 'info';
  event_type: string;
  message: string;
  data_source: DataSource;
}

export interface DeviceDetailResponse {
  device: {
    name: string;
    ip: string;
    hostname: string | null;
    device_type: string;
    role: string;
    vendor: string | null;
    model: string | null;
    os_version: string | null;
    location: string | null;
    description: string | null;
    poll_mode: string;
    ssh_port: number;
    ssh_enabled: boolean;
    ssh_username: string | null;
    ssh_password_env: string | null;
    snmp_enabled: boolean;
    snmp_port: number;
    snmp_version: string;
    snmp_community_env: string | null;
    enabled: boolean;
    archived: boolean;
  };
  latest_poll: DevicePoll | null;
  interfaces: DeviceInterface[];
  alerts: NocAlert[];
  neighbors: TopologyLink[];
}
