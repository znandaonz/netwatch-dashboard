import {
  Activity,
  Cpu,
  GitFork,
  Network,
  RefreshCw,
  Server,
  X,
} from 'lucide-react';
import {useCallback, useEffect, useMemo, useState} from 'react';
import {nocApi} from '../../api/client';
import type {DeviceDetailResponse, DevicePoll, TimeRangeKey} from '../../types/noc';
import {
  formatBps,
  formatLatency,
  formatPercent,
  formatShortTime,
  formatTimestamp,
} from '../../utils/format';
import {TimeSeriesChart} from '../charts/TimeSeriesChart';
import {DataSourceBadge} from '../ui/DataSourceBadge';
import {EmptyState} from '../ui/EmptyState';
import {ReachabilityBadge, SeverityBadge} from '../ui/StatusBadge';
import {TimeRangeSelector} from '../ui/TimeRangeSelector';

interface DeviceDetailDrawerProps {
  deviceName: string | null;
  onClose: () => void;
  onAfterDevicePoll: () => void;
}

export function DeviceDetailDrawer({
  deviceName,
  onClose,
  onAfterDevicePoll,
}: DeviceDetailDrawerProps) {
  const [detail, setDetail] = useState<DeviceDetailResponse | null>(null);
  const [history, setHistory] = useState<DevicePoll[]>([]);
  const [range, setRange] = useState<TimeRangeKey>('1h');
  const [loading, setLoading] = useState(false);
  const [polling, setPolling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async (name: string, windowRange: TimeRangeKey) => {
    setLoading(true);
    setError(null);
    try {
      const [det, hist] = await Promise.all([
        nocApi.getDeviceDetail(name),
        nocApi.getDeviceHistory(name, windowRange, 120),
      ]);
      setDetail(det);
      setHistory(hist);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load device details');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (deviceName) {
      void loadData(deviceName, range);
    }
  }, [deviceName, range, loadData]);

  const handlePollSingle = async () => {
    if (!deviceName) return;
    setPolling(true);
    setError(null);
    try {
      await nocApi.triggerDevicePoll(deviceName);
      await loadData(deviceName, range);
      onAfterDevicePoll();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Device poll failed');
    } finally {
      setPolling(false);
    }
  };

  const labels = useMemo(
    () => history.map((h) => formatShortTime(h.timestamp)),
    [history],
  );

  const cpuMemSeries = useMemo(
    () => [
      {
        label: 'CPU 5s (%)',
        data: history.map((h) => (h.reachable ? h.cpu_5s : null)),
        color: '#38bdf8',
        fillColor: 'rgba(56, 189, 248, 0.12)',
      },
      {
        label: 'CPU 1m (%)',
        data: history.map((h) => (h.reachable ? h.cpu_1m : null)),
        color: '#10b981',
        dashed: true,
      },
      {
        label: 'Memory (%)',
        data: history.map((h) => (h.reachable ? (h.memory_pct ?? null) : null)),
        color: '#8b5cf6',
        dashed: true,
      },
    ],
    [history],
  );

  if (!deviceName) return null;

  const latest = detail?.latest_poll;

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="fixed inset-0 bg-black/65 backdrop-blur-xs" onClick={onClose} />
      <aside
        aria-label={`Device inspector for ${deviceName}`}
        className="relative z-10 w-full max-w-2xl h-full bg-[#0c121e] border-l border-slate-800 shadow-2xl flex flex-col animate-drawer-in"
      >
        {/* Header */}
        <div className="px-4 sm:px-6 py-4 border-b border-slate-800 flex items-center justify-between gap-3 shrink-0">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <Server className="w-4 h-4 text-sky-400 shrink-0" />
              <h2 className="text-base font-bold text-slate-50 truncate">{deviceName}</h2>
              {latest && <ReachabilityBadge reachable={latest.reachable} />}
              {latest?.freshness_status && <span className="text-[10px] text-slate-400">{latest.freshness_status}</span>}
              {latest && <DataSourceBadge source={latest.data_source} />}
            </div>
            <p className="text-xs font-mono text-slate-400 mt-1 truncate">
              {detail?.device.ip ?? '--'}
              {detail?.device.model ? ` · ${detail.device.model}` : ''}
              {detail?.device.os_version ? ` · ${detail.device.os_version}` : ''}
            </p>
          </div>

          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={handlePollSingle}
              disabled={polling}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-60 text-xs font-semibold text-white transition-colors cursor-pointer whitespace-nowrap"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${polling ? 'animate-spin' : ''}`} />
              <span>{polling ? 'Polling...' : 'Poll Node'}</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close device inspector"
              className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800"
            >
              <X className="w-4 h-4" />
            </button>
          </div>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-6 space-y-6">
          {error && (
            <div className="p-3 rounded-lg border border-rose-500/35 bg-rose-500/10 text-xs font-mono text-rose-200">
              {error}
            </div>
          )}

          {loading && !detail ? (
            <div className="space-y-4">
              <div className="h-24 rounded-xl bg-slate-800/40 animate-pulse" />
              <div className="h-56 rounded-xl bg-slate-800/40 animate-pulse" />
            </div>
          ) : (
            <>
              {/* Protocol & Summary Strip */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div className="p-3 rounded-lg bg-[#131c2e] border border-slate-800">
                  <div className="text-[10px] font-mono uppercase text-slate-400">CPU 5s / 1m</div>
                  <div className="text-sm font-bold font-mono text-slate-100 mt-1">
                    {formatPercent(latest?.cpu_5s)} / {formatPercent(latest?.cpu_1m)}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#131c2e] border border-slate-800">
                  <div className="text-[10px] font-mono uppercase text-slate-400">Memory</div>
                  <div className="text-sm font-bold font-mono text-violet-300 mt-1">
                    {formatPercent(latest?.memory_pct)}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#131c2e] border border-slate-800">
                  <div className="text-[10px] font-mono uppercase text-slate-400">ICMP RTT</div>
                  <div className="text-sm font-bold font-mono text-cyan-300 mt-1">
                    {formatLatency(latest?.latency_ms)}
                  </div>
                </div>
                <div className="p-3 rounded-lg bg-[#131c2e] border border-slate-800">
                  <div className="text-[10px] font-mono uppercase text-slate-400">Uptime</div>
                  <div className="text-xs font-semibold font-mono text-slate-200 mt-1.5 truncate">
                    {latest?.uptime || 'Unknown'}
                  </div>
                </div>
              </div>

              {/* Collector protocol pills */}
              {latest && (
                <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                  <span className="text-slate-400">Collectors:</span>
                  <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-200">
                    {latest.collector_used || 'legacy'}
                  </span>
                  {latest.icmp_reachable !== null && latest.icmp_reachable !== undefined && (
                    <span
                      className={`px-2 py-0.5 rounded border ${
                        latest.icmp_reachable
                          ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                          : 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                      }`}
                    >
                      ICMP {latest.icmp_reachable ? 'OK' : 'FAIL'}
                    </span>
                  )}
                  {latest.ssh_reachable !== null && latest.ssh_reachable !== undefined && (
                    <span
                      className={`px-2 py-0.5 rounded border ${
                        latest.ssh_reachable
                          ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                          : 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                      }`}
                    >
                      SSH {latest.ssh_reachable ? 'OK' : 'FAIL'}
                    </span>
                  )}
                  {latest.snmp_reachable !== null && latest.snmp_reachable !== undefined && (
                    <span
                      className={`px-2 py-0.5 rounded border ${
                        latest.snmp_reachable
                          ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                          : 'border-rose-500/30 bg-rose-500/10 text-rose-300'
                      }`}
                    >
                      SNMP {latest.snmp_reachable ? 'OK' : 'FAIL'}
                    </span>
                  )}
                </div>
              )}

              {/* Historical CPU & Memory Chart */}
              <div className="p-4 rounded-xl bg-[#0f1623] border border-slate-800 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-semibold text-slate-100">
                    <Cpu className="w-4 h-4 text-sky-400" />
                    <span>CPU & Memory History</span>
                  </div>
                  <TimeRangeSelector value={range} onChange={setRange} />
                </div>
                {history.length === 0 ? (
                  <EmptyState
                    title="No samples in selected window"
                    description="Click Poll Node above or select a wider time window."
                  />
                ) : (
                  <TimeSeriesChart
                    labels={labels}
                    series={cpuMemSeries}
                    yUnit="%"
                    yMax={100}
                    heightClass="h-52"
                  />
                )}
              </div>

              {/* Interfaces Table */}
              <div className="p-4 rounded-xl bg-[#0f1623] border border-slate-800 space-y-3">
                <div className="flex items-center gap-2 text-xs font-semibold text-slate-100">
                  <Network className="w-4 h-4 text-sky-400" />
                  <span>Interfaces ({detail?.interfaces.length ?? 0})</span>
                </div>
                {!detail?.interfaces.length ? (
                  <p className="text-xs text-slate-400 font-mono">
                    No per-interface telemetry recorded yet for this device.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-[11px] font-mono">
                      <thead className="border-b border-slate-800 text-slate-400">
                        <tr>
                          <th className="py-2 pr-3">Interface</th>
                          <th className="py-2 pr-3">State</th>
                          <th className="py-2 pr-3 text-right">RX</th>
                          <th className="py-2 pr-3 text-right">TX</th>
                          <th className="py-2 text-right">Errors</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/60 tabular-nums">
                        {detail.interfaces.map((intf) => (
                          <tr key={intf.name}>
                            <td className="py-2 pr-3">
                              <div className="text-slate-100 font-medium">{intf.name}</div>
                              {intf.description && (
                                <div className="text-[10px] text-slate-500 truncate max-w-[180px]">
                                  {intf.description}
                                </div>
                              )}
                            </td>
                            <td className="py-2 pr-3">
                              <span
                                className={
                                  intf.oper_status === 'up' ? 'text-emerald-400' : intf.oper_status === 'down' ? 'text-rose-400' : 'text-slate-400'
                                }
                              >
                                {intf.oper_status} {intf.freshness_status === 'stale' ? '(stale)' : ''}
                              </span>
                            </td>
                            <td className="py-2 pr-3 text-right text-sky-300">
                              {formatBps(intf.rx_bps)}
                            </td>
                            <td className="py-2 pr-3 text-right text-emerald-300">
                              {formatBps(intf.tx_bps)}
                            </td>
                            <td className="py-2 text-right text-slate-300">
                              {intf.in_errors + intf.out_errors}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* CDP / LLDP Neighbors */}
              {detail && detail.neighbors.length > 0 && (
                <div className="p-4 rounded-xl bg-[#0f1623] border border-slate-800 space-y-3">
                  <div className="flex items-center gap-2 text-xs font-semibold text-slate-100">
                    <GitFork className="w-4 h-4 text-sky-400" />
                    <span>Discovered Neighbors ({detail.neighbors.length})</span>
                  </div>
                  <div className="space-y-2">
                    {detail.neighbors.map((lnk) => (
                      <div
                        key={`${lnk.protocol}-${lnk.source_interface}-${lnk.target_device}`}
                        className="p-2.5 rounded-lg bg-[#131c2e] border border-slate-800/70 flex items-center justify-between gap-2 text-xs font-mono"
                      >
                        <div className="truncate">
                          <span className="text-slate-300">{lnk.source_interface}</span>
                          <span className="text-slate-500 mx-2">→</span>
                          <span className="text-sky-300 font-semibold">{lnk.target_device}</span>
                          <span className="text-slate-400 ml-1.5">({lnk.target_interface})</span>
                        </div>
                        <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] uppercase text-slate-300 shrink-0">
                          {lnk.protocol}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Device Recent Alerts */}
              {detail && detail.alerts.length > 0 && (
                <div className="p-4 rounded-xl bg-[#0f1623] border border-slate-800 space-y-2.5">
                  <div className="flex items-center gap-2 text-xs font-semibold text-slate-100">
                    <Activity className="w-4 h-4 text-amber-400" />
                    <span>Device Alert History</span>
                  </div>
                  {detail.alerts.slice(0, 5).map((a) => (
                    <div
                      key={a.id}
                      className="p-2.5 rounded-lg bg-[#131c2e] border border-slate-800/70 flex items-center justify-between gap-2 text-xs"
                    >
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <SeverityBadge severity={a.severity} />
                          <span className="font-medium text-slate-200 truncate">{a.title}</span>
                        </div>
                        <p className="text-[11px] font-mono text-slate-400 mt-0.5 truncate">
                          {a.message}
                        </p>
                      </div>
                      <span className="text-[10px] font-mono text-slate-500 shrink-0">
                        {formatTimestamp(a.last_seen_at)}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  );
}
