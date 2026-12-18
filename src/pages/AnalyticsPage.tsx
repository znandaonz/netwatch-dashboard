import {Activity, ArrowDownUp, Cpu, LineChart} from 'lucide-react';
import {useEffect, useMemo, useState} from 'react';
import {nocApi} from '../api/client';
import {TimeSeriesChart} from '../components/charts/TimeSeriesChart';
import {Card, CardHeader} from '../components/ui/Card';
import {DataSourceBadge} from '../components/ui/DataSourceBadge';
import {EmptyState} from '../components/ui/EmptyState';
import {TimeRangeSelector} from '../components/ui/TimeRangeSelector';
import type {DevicePoll, TimeRangeKey} from '../types/noc';
import {
  formatBps,
  formatLatency,
  formatPercent,
  formatShortTime,
  formatTimestamp,
} from '../utils/format';

interface AnalyticsPageProps {
  devices: DevicePoll[];
  initialDevice: string | null;
}

export function AnalyticsPage({devices, initialDevice}: AnalyticsPageProps) {
  const [selectedName, setSelectedName] = useState<string>(
    initialDevice ?? devices[0]?.device_name ?? '',
  );
  const [range, setRange] = useState<TimeRangeKey>('1h');
  const [history, setHistory] = useState<DevicePoll[]>([]);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!selectedName && devices.length > 0) {
      setSelectedName(devices[0].device_name);
    }
  }, [devices, selectedName]);

  useEffect(() => {
    if (!selectedName) return;
    let cancelled = false;
    setLoading(true);
    nocApi
      .getDeviceHistory(selectedName, range, 120)
      .then((rows) => {
        if (!cancelled) setHistory(rows);
      })
      .catch(() => {
        if (!cancelled) setHistory([]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedName, range, devices]);

  const activeDevice = devices.find((d) => d.device_name === selectedName);
  const labels = useMemo(() => history.map((r) => formatShortTime(r.timestamp)), [history]);

  const cpuMemSeries = useMemo(
    () => [
      {
        label: 'CPU 5s (%)',
        data: history.map((r) => (r.reachable ? r.cpu_5s : null)),
        color: '#38bdf8',
        fillColor: 'rgba(56, 189, 248, 0.12)',
      },
      {
        label: 'CPU 1m (%)',
        data: history.map((r) => (r.reachable ? r.cpu_1m : null)),
        color: '#10b981',
        dashed: true,
      },
      {
        label: 'Memory (%)',
        data: history.map((r) => (r.reachable ? (r.memory_pct ?? null) : null)),
        color: '#8b5cf6',
      },
    ],
    [history],
  );

  const latencyLossSeries = useMemo(
    () => [
      {
        label: 'Latency (ms)',
        data: history.map((r) => (r.reachable ? (r.latency_ms ?? null) : null)),
        color: '#22d3ee',
        fillColor: 'rgba(34, 211, 238, 0.10)',
        yAxisID: 'y' as const,
      },
      {
        label: 'Packet Loss (%)',
        data: history.map((r) => r.packet_loss_pct ?? null),
        color: '#f43f5e',
        dashed: true,
        yAxisID: 'y1' as const,
      },
    ],
    [history],
  );

  const trafficSeries = useMemo(
    () => [
      {
        label: 'RX (Mbps)',
        data: history.map((r) =>
          r.reachable && r.rx_bps !== null && r.rx_bps !== undefined
            ? Number((r.rx_bps / 1e6).toFixed(2))
            : null,
        ),
        color: '#38bdf8',
        fillColor: 'rgba(56, 189, 248, 0.12)',
      },
      {
        label: 'TX (Mbps)',
        data: history.map((r) =>
          r.reachable && r.tx_bps !== null && r.tx_bps !== undefined
            ? Number((r.tx_bps / 1e6).toFixed(2))
            : null,
        ),
        color: '#10b981',
      },
    ],
    [history],
  );

  const recentRows = useMemo(() => [...history].reverse().slice(0, 12), [history]);

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4 p-4 rounded-xl bg-[#0f1623] border border-slate-800/90">
        <div className="flex flex-wrap items-center gap-3">
          <label htmlFor="analytics-device-select" className="text-xs font-medium text-slate-400">
            Target Device
          </label>
          <select
            id="analytics-device-select"
            value={selectedName}
            onChange={(e) => setSelectedName(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-[#090d16] border border-slate-700 text-xs font-mono text-slate-100 focus:outline-none focus:border-sky-500"
          >
            {devices.map((d) => (
              <option key={d.device_name} value={d.device_name}>
                {d.device_name} ({d.device_ip})
              </option>
            ))}
          </select>
          {activeDevice && <DataSourceBadge source={activeDevice.data_source} />}
        </div>

        <TimeRangeSelector value={range} onChange={setRange} />
      </div>

      {!selectedName ? (
        <EmptyState
          title="No device selected"
          description="Add or select a monitored device to inspect historical telemetry."
        />
      ) : (
        <>
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            <Card>
              <CardHeader
                title="CPU & Memory Utilization"
                subtitle={`${selectedName} · ${history.length} samples`}
                icon={<Cpu className="w-4 h-4" />}
              />
              <div className="p-4">
                {loading && history.length === 0 ? (
                  <div className="h-60 rounded-lg bg-slate-800/40 animate-pulse" />
                ) : (
                  <TimeSeriesChart labels={labels} series={cpuMemSeries} yUnit="%" yMax={100} />
                )}
              </div>
            </Card>

            <Card>
              <CardHeader
                title="ICMP Latency & Packet Loss"
                subtitle={`${selectedName} · ${range}`}
                icon={<Activity className="w-4 h-4" />}
              />
              <div className="p-4">
                <TimeSeriesChart
                  labels={labels}
                  series={latencyLossSeries}
                  yUnit="ms"
                  y1Unit="%"
                  y1Max={100}
                />
              </div>
            </Card>
          </div>

          <Card>
            <CardHeader
              title="Aggregate Interface Bandwidth"
              subtitle={`${selectedName} · Mbps`}
              icon={<ArrowDownUp className="w-4 h-4" />}
            />
            <div className="p-4">
              <TimeSeriesChart labels={labels} series={trafficSeries} yUnit="Mbps" heightClass="h-56" />
            </div>
          </Card>

          <Card>
            <CardHeader
              title="Recent Telemetry Samples"
              subtitle={`Last ${recentRows.length} poll records`}
              icon={<LineChart className="w-4 h-4" />}
            />
            <div className="p-4 overflow-x-auto">
              <table className="w-full text-left text-xs font-mono">
                <thead className="border-b border-slate-800 text-[11px] text-slate-400">
                  <tr>
                    <th className="py-2 pr-4">Timestamp</th>
                    <th className="py-2 pr-4">Source</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4 text-right">CPU 5s</th>
                    <th className="py-2 pr-4 text-right">Mem</th>
                    <th className="py-2 pr-4 text-right">RTT</th>
                    <th className="py-2 pr-4 text-right">RX / TX</th>
                    <th className="py-2">Error / Notes</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70 tabular-nums">
                  {recentRows.map((row, idx) => (
                    <tr key={row.id ?? `${row.timestamp}-${idx}`}>
                      <td className="py-2 pr-4 text-slate-300 whitespace-nowrap">
                        {formatTimestamp(row.timestamp)}
                      </td>
                      <td className="py-2 pr-4">
                        <DataSourceBadge source={row.data_source} compact />
                      </td>
                      <td
                        className={`py-2 pr-4 font-semibold ${
                          row.reachable === true
                            ? 'text-emerald-400'
                            : row.reachable === false
                              ? 'text-rose-400'
                              : 'text-slate-400'
                        }`}
                      >
                        {row.reachable === true
                          ? 'ONLINE'
                          : row.reachable === false
                            ? 'OFFLINE'
                            : 'UNKNOWN'}
                      </td>
                      <td className="py-2 pr-4 text-right">{formatPercent(row.cpu_5s)}</td>
                      <td className="py-2 pr-4 text-right">{formatPercent(row.memory_pct)}</td>
                      <td className="py-2 pr-4 text-right text-cyan-300">
                        {formatLatency(row.latency_ms)}
                      </td>
                      <td className="py-2 pr-4 text-right whitespace-nowrap text-slate-300">
                        {row.reachable === true
                          ? `${formatBps(row.rx_bps)} / ${formatBps(row.tx_bps)}`
                          : '--'}
                      </td>
                      <td className="py-2 text-slate-400 truncate max-w-xs">
                        {row.error || `Uptime: ${row.uptime || 'Unknown'}`}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
