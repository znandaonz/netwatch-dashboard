import {LayoutGrid, List, Router, Server, Shield} from 'lucide-react';
import {useState} from 'react';
import type {DevicePoll} from '../../types/noc';
import {
  formatBps,
  formatLatency,
  formatPercent,
  formatRelativeTime,
  getUtilizationTone,
} from '../../utils/format';
import {Card, CardHeader} from '../ui/Card';
import {DataSourceBadge} from '../ui/DataSourceBadge';
import {EmptyState, LoadingCardSkeleton} from '../ui/EmptyState';
import {ReachabilityBadge} from '../ui/StatusBadge';

export type StatusFilter = 'all' | 'up' | 'down';

interface DeviceStatusPanelProps {
  devices: DevicePoll[];
  selectedDevice: string | null;
  onSelectDevice: (name: string) => void;
  filter: StatusFilter;
  onFilterChange: (next: StatusFilter) => void;
  isLoading: boolean;
}

function RoleIcon({role}: {role?: string}) {
  if (role === 'gateway' || role === 'firewall') {
    return <Shield className="w-4 h-4 text-cyan-400" />;
  }
  if (role === 'server') {
    return <Server className="w-4 h-4 text-sky-400" />;
  }
  return <Router className="w-4 h-4 text-sky-400" />;
}

export function DeviceStatusPanel({
  devices,
  selectedDevice,
  onSelectDevice,
  filter,
  onFilterChange,
  isLoading,
}: DeviceStatusPanelProps) {
  const [viewMode, setViewMode] = useState<'grid' | 'table'>('grid');

  return (
    <Card>
      <CardHeader
        title="Device Status Matrix"
        subtitle={`${devices.length} visible node${devices.length === 1 ? '' : 's'} · Click a node to inspect telemetry`}
        icon={<Server className="w-4 h-4" />}
        right={
          <div className="flex flex-wrap items-center gap-2">
            <div
              role="group"
              aria-label="Filter devices by reachability"
              className="inline-flex items-center p-0.5 rounded-lg bg-[#090d16] border border-slate-800"
            >
              {(['all', 'up', 'down'] as const).map((key) => {
                const active = filter === key;
                const label = key === 'all' ? 'All' : key === 'up' ? 'Online' : 'Offline';
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => onFilterChange(key)}
                    className={`px-2.5 py-1 text-[11px] font-medium rounded-md transition-colors ${
                      active
                        ? 'bg-slate-800 text-slate-100'
                        : 'text-slate-400 hover:text-slate-200'
                    }`}
                  >
                    {label}
                  </button>
                );
              })}
            </div>

            <div className="inline-flex items-center p-0.5 rounded-lg bg-[#090d16] border border-slate-800">
              <button
                type="button"
                onClick={() => setViewMode('grid')}
                aria-label="Card grid view"
                className={`p-1.5 rounded-md transition-colors ${
                  viewMode === 'grid'
                    ? 'bg-slate-800 text-sky-300'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <LayoutGrid className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setViewMode('table')}
                aria-label="Dense table view"
                className={`p-1.5 rounded-md transition-colors ${
                  viewMode === 'table'
                    ? 'bg-slate-800 text-sky-300'
                    : 'text-slate-400 hover:text-slate-200'
                }`}
              >
                <List className="w-3.5 h-3.5" />
              </button>
            </div>
          </div>
        }
      />

      <div className="p-4">
        {isLoading ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {Array.from({length: 3}).map((_, i) => (
              <LoadingCardSkeleton key={i} height="h-44" />
            ))}
          </div>
        ) : devices.length === 0 ? (
          <EmptyState
            title="No matching devices"
            description="Adjust your hostname/IP search query or status filter to view monitored devices."
          />
        ) : viewMode === 'grid' ? (
          <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
            {devices.map((device) => {
              const isSelected = device.device_name === selectedDevice;
              const cpuTone = getUtilizationTone(device.cpu_5s, 70, 85);
              const memTone = getUtilizationTone(device.memory_pct, 75, 90);
              const cpuBarWidth = Math.min(100, Math.max(0, device.cpu_5s ?? 0));

              return (
                <button
                  key={device.device_name}
                  type="button"
                  onClick={() => onSelectDevice(device.device_name)}
                  className={`text-left w-full min-w-0 h-full flex flex-col justify-between p-4 rounded-xl border transition-all duration-150 cursor-pointer bg-[#131c2e]/70 hover:bg-[#131c2e] ${
                    isSelected
                      ? 'border-sky-500 ring-1 ring-sky-500/40'
                      : device.reachable === false
                        ? 'border-rose-500/35 hover:border-rose-500/60'
                        : 'border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-start justify-between gap-2 min-w-0">
                    <div className="flex items-start gap-2.5 min-w-0">
                      <div className="w-8 h-8 rounded-lg bg-[#090d16] border border-slate-800 flex items-center justify-center shrink-0 mt-0.5">
                        <RoleIcon role={device.role} />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2 min-w-0">
                          <h3 className="text-sm font-semibold text-slate-100 truncate">
                            {device.device_name}
                          </h3>
                          <DataSourceBadge source={device.data_source} compact />
                        </div>
                        <p className="text-[11px] font-mono text-slate-400 truncate mt-0.5">
                          {device.device_ip}
                          {device.model ? ` · ${device.model}` : ''}
                        </p>
                      </div>
                    </div>

                    <ReachabilityBadge reachable={device.reachable} />
                    {device.freshness_status && <span className="text-[10px] text-slate-400">{device.freshness_status}</span>}
                  </div>

                  {device.reachable === true ? (
                    <div className="mt-4 pt-3 border-t border-slate-800/80 space-y-3">
                      {/* CPU + Mem bars */}
                      <div className="space-y-1.5">
                        <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5 text-[11px]">
                          <span className="text-slate-400">CPU (5s / 1m / 5m)</span>
                          <span className={`font-mono tabular-nums font-semibold ${cpuTone.text}`}>
                            {formatPercent(device.cpu_5s)}
                            <span className="text-slate-600 mx-1">/</span>
                            {formatPercent(device.cpu_1m)}
                            <span className="text-slate-600 mx-1">/</span>
                            {formatPercent(device.cpu_5m)}
                          </span>
                        </div>
                        <div className="h-1.5 w-full rounded-full bg-slate-800 overflow-hidden">
                          <div
                            className={`h-full rounded-full transition-all duration-300 ${cpuTone.bar}`}
                            style={{width: `${cpuBarWidth}%`}}
                          />
                        </div>
                      </div>

                      {/* Dense telemetry row */}
                      <div className="grid grid-cols-3 gap-2 pt-1 text-[11px] font-mono tabular-nums">
                        <div className="min-w-0 p-2 rounded-lg bg-[#090d16]/70 border border-slate-800/70">
                          <div className="text-[10px] text-slate-500 truncate">MEMORY</div>
                          <div className={`font-semibold mt-0.5 truncate ${memTone.text}`}>
                            {formatPercent(device.memory_pct)}
                          </div>
                        </div>
                        <div className="min-w-0 p-2 rounded-lg bg-[#090d16]/70 border border-slate-800/70">
                          <div className="text-[10px] text-slate-500 truncate">RTT</div>
                          <div className="font-semibold text-cyan-300 mt-0.5 truncate">
                            {formatLatency(device.latency_ms)}
                          </div>
                        </div>
                        <div className="min-w-0 p-2 rounded-lg bg-[#090d16]/70 border border-slate-800/70">
                          <div className="text-[10px] text-slate-500 truncate">INTF</div>
                          <div className="font-semibold mt-0.5 truncate">
                            <span className="text-emerald-400">{device.interfaces_up ?? 0}</span>
                            <span className="text-slate-600">/</span>
                            <span className="text-slate-400">{device.interfaces_down ?? 0}</span>
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center justify-between text-[11px] font-mono text-slate-400 pt-0.5">
                        <span className="truncate">
                          {formatBps(device.rx_bps)} in · {formatBps(device.tx_bps)} out
                        </span>
                        <span className="text-slate-500 shrink-0 ml-2">
                          {formatRelativeTime(device.timestamp)}
                        </span>
                      </div>
                    </div>
                  ) : (
                    <div className="mt-4 pt-3 border-t border-slate-800/80 space-y-2">
                      <p className={`text-xs font-mono leading-relaxed line-clamp-2 ${
                        device.reachable === false ? 'text-rose-300/90' : 'text-slate-300'
                      }`}>
                        {device.reachable === false
                          ? device.error || 'Host failed ICMP/SSH/SNMP reachability checks.'
                          : device.error || 'Polling failed; device reachability is unknown.'}
                      </p>
                      <div className="flex items-center justify-between text-[11px] font-mono text-slate-500">
                        <span>
                          Loss: {formatPercent(
                            device.reachable === null ? null : (device.packet_loss_pct ?? 100),
                          )}
                        </span>
                        <span>{formatRelativeTime(device.timestamp)}</span>
                      </div>
                    </div>
                  )}
                </button>
              );
            })}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-800 text-[11px] font-mono uppercase text-slate-400">
                <tr>
                  <th className="py-2.5 pr-4 font-medium">Device</th>
                  <th className="py-2.5 pr-4 font-medium">Source</th>
                  <th className="py-2.5 pr-4 font-medium">Status</th>
                  <th className="py-2.5 pr-4 font-medium text-right">CPU 5s</th>
                  <th className="py-2.5 pr-4 font-medium text-right">Mem</th>
                  <th className="py-2.5 pr-4 font-medium text-right">RTT</th>
                  <th className="py-2.5 pr-4 font-medium text-right">Traffic (RX / TX)</th>
                  <th className="py-2.5 pr-4 font-medium text-right">Intf</th>
                  <th className="py-2.5 font-medium text-right">Updated</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/70 font-mono tabular-nums">
                {devices.map((device) => {
                  const isSelected = device.device_name === selectedDevice;
                  const cpuTone = getUtilizationTone(device.cpu_5s, 70, 85);
                  return (
                    <tr
                      key={device.device_name}
                      onClick={() => onSelectDevice(device.device_name)}
                      className={`cursor-pointer transition-colors ${
                        isSelected ? 'bg-sky-500/10' : 'hover:bg-slate-800/40'
                      }`}
                    >
                      <td className="py-2.5 pr-4">
                        <div className="font-sans font-semibold text-slate-100">
                          {device.device_name}
                        </div>
                        <div className="text-[11px] text-slate-400">{device.device_ip}</div>
                      </td>
                      <td className="py-2.5 pr-4">
                        <DataSourceBadge source={device.data_source} compact />
                      </td>
                      <td className="py-2.5 pr-4">
                        <ReachabilityBadge reachable={device.reachable} />
                        {device.freshness_status && <span className="ml-2 text-[10px] text-slate-400">{device.freshness_status}</span>}
                      </td>
                      <td className={`py-2.5 pr-4 text-right font-semibold ${cpuTone.text}`}>
                        {formatPercent(device.cpu_5s)}
                      </td>
                      <td className="py-2.5 pr-4 text-right text-slate-200">
                        {formatPercent(device.memory_pct)}
                      </td>
                      <td className="py-2.5 pr-4 text-right text-cyan-300">
                        {formatLatency(device.latency_ms)}
                      </td>
                      <td className="py-2.5 pr-4 text-right text-slate-300 whitespace-nowrap">
                        {device.reachable === true
                          ? `${formatBps(device.rx_bps)} / ${formatBps(device.tx_bps)}`
                          : '--'}
                      </td>
                      <td className="py-2.5 pr-4 text-right whitespace-nowrap">
                        {device.reachable === true ? (
                          <>
                            <span className="text-emerald-400">{device.interfaces_up ?? 0}</span>
                            <span className="text-slate-600">/</span>
                            <span className="text-slate-400">{device.interfaces_down ?? 0}</span>
                          </>
                        ) : (
                          '--'
                        )}
                      </td>
                      <td className="py-2.5 text-right text-slate-500 whitespace-nowrap">
                        {formatRelativeTime(device.timestamp)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </Card>
  );
}
