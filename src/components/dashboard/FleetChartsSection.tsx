import {Activity, ArrowDownUp, Cpu} from 'lucide-react';
import {useMemo} from 'react';
import type {DataSource, FleetHistoryPoint, TimeRangeKey} from '../../types/noc';
import {formatShortTime} from '../../utils/format';
import {TimeSeriesChart} from '../charts/TimeSeriesChart';
import {Card, CardHeader} from '../ui/Card';
import {DataSourceBadge} from '../ui/DataSourceBadge';
import {EmptyState} from '../ui/EmptyState';
import {TimeRangeSelector} from '../ui/TimeRangeSelector';

interface FleetChartsSectionProps {
  history: FleetHistoryPoint[];
  timeRange: TimeRangeKey;
  onTimeRangeChange: (next: TimeRangeKey) => void;
  isLoading: boolean;
}

export function FleetChartsSection({
  history,
  timeRange,
  onTimeRangeChange,
  isLoading,
}: FleetChartsSectionProps) {
  const labels = useMemo(
    () => history.map((pt) => formatShortTime(pt.timestamp)),
    [history],
  );

  const windowSource: DataSource = useMemo(() => {
    const live = history.reduce((acc, p) => acc + p.live_samples, 0);
    const sim = history.reduce((acc, p) => acc + p.simulated_samples, 0);
    if (live > 0 && sim === 0) return 'live';
    if (sim > 0 && live === 0) return 'simulated';
    return live > 0 ? 'live' : 'simulated';
  }, [history]);

  const cpuSeries = useMemo(
    () => [
      {
        label: 'Avg CPU 5s (%)',
        data: history.map((p) => p.avg_cpu_5s),
        color: '#38bdf8',
        fillColor: 'rgba(56, 189, 248, 0.10)',
      },
      {
        label: 'Avg Memory (%)',
        data: history.map((p) => p.avg_memory_pct),
        color: '#8b5cf6',
        dashed: true,
      },
    ],
    [history],
  );

  const bandwidthSeries = useMemo(
    () => [
      {
        label: 'Ingress RX (Mbps)',
        data: history.map((p) =>
          p.total_rx_bps > 0 ? Number((p.total_rx_bps / 1e6).toFixed(2)) : 0,
        ),
        color: '#38bdf8',
        fillColor: 'rgba(56, 189, 248, 0.12)',
      },
      {
        label: 'Egress TX (Mbps)',
        data: history.map((p) =>
          p.total_tx_bps > 0 ? Number((p.total_tx_bps / 1e6).toFixed(2)) : 0,
        ),
        color: '#10b981',
        fillColor: 'rgba(16, 185, 129, 0.08)',
      },
    ],
    [history],
  );

  const latencySeries = useMemo(
    () => [
      {
        label: 'Avg Latency (ms)',
        data: history.map((p) => p.avg_latency_ms),
        color: '#22d3ee',
        fillColor: 'rgba(34, 211, 238, 0.08)',
        yAxisID: 'y' as const,
      },
      {
        label: 'Packet Loss (%)',
        data: history.map((p) => p.avg_packet_loss_pct),
        color: '#f43f5e',
        dashed: true,
        yAxisID: 'y1' as const,
      },
    ],
    [history],
  );

  const hasBandwidthSamples = history.some((p) => p.total_rx_bps > 0 || p.total_tx_bps > 0);
  const hasLatencySamples = history.some((p) => p.avg_latency_ms !== null);
  const hasCpuSamples = history.some((p) => p.avg_cpu_5s !== null);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <h2 className="text-sm font-semibold text-slate-100">
            Telemetry Trends
          </h2>
          {history.length > 0 && <DataSourceBadge source={windowSource} />}
        </div>
        <TimeRangeSelector value={timeRange} onChange={onTimeRangeChange} />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 xl:grid-cols-3 gap-4">
        {/* 1. Bandwidth & Traffic */}
        <Card className="flex flex-col">
          <CardHeader
            title="Network Bandwidth"
            subtitle={`Aggregate RX / TX · ${timeRange}`}
            icon={<ArrowDownUp className="w-4 h-4" />}
          />
          <div className="p-4 flex-1 flex flex-col justify-center min-w-0">
            {isLoading ? (
              <div className="h-56 rounded-lg bg-slate-800/40 animate-pulse" />
            ) : !hasBandwidthSamples ? (
              <EmptyState
                className="min-h-56"
                title="No bandwidth samples yet"
                description="Run a poll cycle with SNMP/SSH or demo mode to populate RX/TX interface rates."
              />
            ) : (
              <TimeSeriesChart
                labels={labels}
                series={bandwidthSeries}
                yUnit="Mbps"
                heightClass="h-56"
              />
            )}
          </div>
        </Card>

        {/* 2. Latency & Packet Loss */}
        <Card className="flex flex-col">
          <CardHeader
            title="Latency & Packet Loss"
            subtitle={`ICMP RTT & loss · ${timeRange}`}
            icon={<Activity className="w-4 h-4" />}
          />
          <div className="p-4 flex-1 flex flex-col justify-center min-w-0">
            {isLoading ? (
              <div className="h-56 rounded-lg bg-slate-800/40 animate-pulse" />
            ) : !hasLatencySamples ? (
              <EmptyState
                className="min-h-56"
                title="No ICMP latency samples yet"
                description="Run a poll cycle to record ICMP round-trip latency and packet loss."
              />
            ) : (
              <TimeSeriesChart
                labels={labels}
                series={latencySeries}
                yUnit="ms"
                y1Unit="%"
                y1Max={100}
                heightClass="h-56"
              />
            )}
          </div>
        </Card>

        {/* 3. Fleet CPU & Memory */}
        <Card className="flex flex-col lg:col-span-2 xl:col-span-1">
          <CardHeader
            title="CPU & Memory Utilization"
            subtitle={`Fleet average · ${timeRange}`}
            icon={<Cpu className="w-4 h-4" />}
          />
          <div className="p-4 flex-1 flex flex-col justify-center min-w-0">
            {isLoading ? (
              <div className="h-56 rounded-lg bg-slate-800/40 animate-pulse" />
            ) : !hasCpuSamples ? (
              <EmptyState
                className="min-h-56"
                title="No compute samples yet"
                description="Waiting for SSH/SNMP or demo poll data in this time window."
              />
            ) : (
              <TimeSeriesChart
                labels={labels}
                series={cpuSeries}
                yUnit="%"
                yMax={100}
                heightClass="h-56"
              />
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
