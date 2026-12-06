import {GitFork, Info} from 'lucide-react';
import {Card, CardHeader} from '../components/ui/Card';
import {DataSourceBadge} from '../components/ui/DataSourceBadge';
import {EmptyState} from '../components/ui/EmptyState';
import {ReachabilityBadge} from '../components/ui/StatusBadge';
import type {TopologyResponse} from '../types/noc';
import {formatRelativeTime} from '../utils/format';

interface TopologyPreviewPageProps {
  topology: TopologyResponse | null;
  onSelectDevice: (name: string) => void;
}

export function TopologyPreviewPage({topology, onSelectDevice}: TopologyPreviewPageProps) {
  const nodes = topology?.nodes ?? [];
  const links = topology?.links ?? [];

  return (
    <div className="space-y-6">
      <div className="px-4 py-3 rounded-xl border border-sky-500/25 bg-sky-500/8 flex items-center gap-3 text-xs text-sky-200">
        <Info className="w-4 h-4 text-sky-400 shrink-0" />
        <span>
          Displaying CDP/LLDP neighbor adjacencies discovered from backend polling
          ({topology?.summary.live_links ?? 0} live links, {topology?.summary.simulated_links ?? 0} simulated links).
          Interactive graph canvas &amp; link-inspection overlay will arrive in Phase 3.
        </span>
      </div>

      <div className="grid grid-cols-1 xl:grid-cols-3 gap-6">
        <Card className="xl:col-span-1">
          <CardHeader
            title="Discovered Nodes"
            subtitle={`${nodes.length} network entities`}
            icon={<GitFork className="w-4 h-4" />}
          />
          <div className="p-4 space-y-2.5">
            {nodes.length === 0 ? (
              <EmptyState
                title="No topology nodes"
                description="Run a poll cycle to discover devices and neighbors."
              />
            ) : (
              nodes.map((node) => (
                <button
                  key={node.id}
                  type="button"
                  onClick={() => node.managed && onSelectDevice(node.id)}
                  className="w-full text-left p-3 rounded-lg bg-[#131c2e]/70 border border-slate-800 hover:border-slate-700 flex items-center justify-between gap-2 transition-colors cursor-pointer"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-xs font-semibold text-slate-100 truncate">
                        {node.id}
                      </span>
                      <DataSourceBadge source={node.data_source} compact />
                    </div>
                    <p className="text-[11px] font-mono text-slate-400 mt-0.5 truncate">
                      {node.ip ?? 'Unresolved IP'} · {node.role}
                      {node.model ? ` · ${node.model}` : ''}
                    </p>
                  </div>
                  <ReachabilityBadge reachable={node.reachable} />
                </button>
              ))
            )}
          </div>
        </Card>

        <Card className="xl:col-span-2">
          <CardHeader
            title="Adjacency Links (CDP / LLDP)"
            subtitle={`${links.length} discovered neighbor links`}
            icon={<GitFork className="w-4 h-4" />}
          />
          <div className="p-4 overflow-x-auto">
            {links.length === 0 ? (
              <EmptyState
                title="No CDP/LLDP links discovered yet"
                description="Poll Cisco devices with CDP/LLDP enabled or run demo simulation to populate neighbor links."
              />
            ) : (
              <table className="w-full text-left text-xs font-mono">
                <thead className="border-b border-slate-800 text-[11px] text-slate-400">
                  <tr>
                    <th className="py-2 pr-4">Source Device</th>
                    <th className="py-2 pr-4">Local Intf</th>
                    <th className="py-2 pr-4">Target Neighbor</th>
                    <th className="py-2 pr-4">Remote Port</th>
                    <th className="py-2 pr-4">Protocol</th>
                    <th className="py-2 pr-4">Source</th>
                    <th className="py-2 pr-4">Freshness</th>
                    <th className="py-2 text-right">Last Seen</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {links.map((lnk) => (
                    <tr key={lnk.id} className="hover:bg-slate-800/35">
                      <td className="py-2.5 pr-4">
                        <button
                          type="button"
                          onClick={() => onSelectDevice(lnk.source_device)}
                          className="text-sky-300 font-semibold hover:underline cursor-pointer"
                        >
                          {lnk.source_device}
                        </button>
                      </td>
                      <td className="py-2.5 pr-4 text-slate-300">{lnk.source_interface}</td>
                      <td className="py-2.5 pr-4 text-slate-100">{lnk.target_device}</td>
                      <td className="py-2.5 pr-4 text-slate-300">{lnk.target_interface}</td>
                      <td className="py-2.5 pr-4">
                        <span className="px-1.5 py-0.5 rounded bg-slate-800 text-[10px] uppercase text-cyan-300">
                          {lnk.protocol}
                        </span>
                      </td>
                      <td className="py-2.5 pr-4">
                        <DataSourceBadge source={lnk.data_source} compact />
                      </td>
                      <td className="py-2.5 pr-4 text-slate-400">{lnk.freshness_status ?? 'unknown'}</td>
                      <td className="py-2.5 text-right text-slate-500">
                        {formatRelativeTime(lnk.last_seen)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </Card>
      </div>
    </div>
  );
}
