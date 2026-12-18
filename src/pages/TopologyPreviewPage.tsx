import {GitFork, Info, Plus, Trash2} from 'lucide-react';
import {useState} from 'react';
import type {FormEvent} from 'react';
import {nocApi} from '../api/client';
import {Card, CardHeader} from '../components/ui/Card';
import {DataSourceBadge} from '../components/ui/DataSourceBadge';
import {EmptyState} from '../components/ui/EmptyState';
import {ReachabilityBadge} from '../components/ui/StatusBadge';
import type {TopologyResponse} from '../types/noc';
import {formatRelativeTime} from '../utils/format';

interface TopologyPreviewPageProps {
  topology: TopologyResponse | null;
  onSelectDevice: (name: string) => void;
  onTopologyChanged: () => Promise<void> | void;
}

interface LinkFormState {
  source_device: string;
  source_interface: string;
  target_device: string;
  target_interface: string;
}

const EMPTY_LINK_FORM: LinkFormState = {
  source_device: '',
  source_interface: '',
  target_device: '',
  target_interface: '',
};

const LINK_FIELDS: Array<{
  field: keyof LinkFormState;
  label: string;
  placeholder: string;
  list?: string;
}> = [
  {field: 'source_device', label: 'Source Device', placeholder: 'Core-Router-01', list: 'topology-device-names'},
  {field: 'source_interface', label: 'Source Interface', placeholder: 'Gi0/0'},
  {field: 'target_device', label: 'Target Device', placeholder: 'Dist-Switch-01', list: 'topology-device-names'},
  {field: 'target_interface', label: 'Target Interface', placeholder: 'Gi0/1'},
];

export function TopologyPreviewPage({
  topology,
  onSelectDevice,
  onTopologyChanged,
}: TopologyPreviewPageProps) {
  const nodes = topology?.nodes ?? [];
  const links = topology?.links ?? [];

  const [linkForm, setLinkForm] = useState<LinkFormState>(EMPTY_LINK_FORM);
  const [creatingLink, setCreatingLink] = useState(false);
  const [deletingLinkId, setDeletingLinkId] = useState<number | null>(null);
  const [linkError, setLinkError] = useState<string | null>(null);

  const updateField = (field: keyof LinkFormState, value: string) => {
    setLinkForm((prev) => ({...prev, [field]: value}));
  };

  const handleCreateLink = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const payload = {
      source_device: linkForm.source_device.trim(),
      source_interface: linkForm.source_interface.trim(),
      target_device: linkForm.target_device.trim(),
      target_interface: linkForm.target_interface.trim(),
    };
    if (
      !payload.source_device ||
      !payload.source_interface ||
      !payload.target_device ||
      !payload.target_interface
    ) {
      setLinkError('All four fields are required to add a manual link.');
      return;
    }

    setCreatingLink(true);
    setLinkError(null);
    try {
      await nocApi.createTopologyLink(payload);
      setLinkForm(EMPTY_LINK_FORM);
      await onTopologyChanged();
    } catch (err) {
      setLinkError(err instanceof Error ? err.message : 'Failed to create manual link');
    } finally {
      setCreatingLink(false);
    }
  };

  const handleDeleteLink = async (linkId: number) => {
    setDeletingLinkId(linkId);
    setLinkError(null);
    try {
      await nocApi.deleteTopologyLink(linkId);
      await onTopologyChanged();
    } catch (err) {
      setLinkError(err instanceof Error ? err.message : 'Failed to delete topology link');
    } finally {
      setDeletingLinkId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="px-4 py-3 rounded-xl border border-sky-500/25 bg-sky-500/8 flex items-center gap-3 text-xs text-sky-200">
        <Info className="w-4 h-4 text-sky-400 shrink-0" />
        <span>
          Displaying CDP/LLDP neighbor adjacencies discovered from backend polling and
          operator-defined manual links
          ({topology?.summary.live_links ?? 0} live links, {topology?.summary.simulated_links ?? 0} simulated links).
          Interactive graph canvas &amp; link-inspection overlay will arrive in Phase 3.
        </span>
      </div>

      <Card>
        <CardHeader
          title="Add Manual Link"
          subtitle="Operator-defined adjacency for unmanaged or non-CDP/LLDP links"
          icon={<Plus className="w-4 h-4" />}
        />
        <form onSubmit={(event) => void handleCreateLink(event)} className="p-4 space-y-3">
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-3">
            {LINK_FIELDS.map((item) => (
              <label
                key={item.field}
                htmlFor={`manual-link-${item.field}`}
                className="flex flex-col gap-1"
              >
                <span className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
                  {item.label}
                </span>
                <input
                  id={`manual-link-${item.field}`}
                  name={item.field}
                  type="text"
                  required
                  autoComplete="off"
                  list={item.list}
                  value={linkForm[item.field]}
                  onChange={(event) => updateField(item.field, event.target.value)}
                  disabled={creatingLink}
                  placeholder={item.placeholder}
                  className="w-full px-2.5 py-1.5 rounded-lg bg-[#131c2e] border border-slate-800 text-xs font-mono text-slate-100 placeholder:text-slate-500 focus:outline-none focus:border-sky-500/60 disabled:opacity-60"
                />
              </label>
            ))}
          </div>

          <datalist id="topology-device-names">
            {nodes.map((node) => (
              <option key={node.id} value={node.id} />
            ))}
          </datalist>

          {linkError && (
            <div
              role="alert"
              className="px-3 py-2 rounded-lg border border-rose-500/35 bg-rose-500/10 text-xs font-mono text-rose-200"
            >
              {linkError}
            </div>
          )}

          <div className="flex items-center justify-end">
            <button
              type="submit"
              disabled={creatingLink}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 disabled:opacity-60 text-xs font-semibold text-white transition-colors cursor-pointer whitespace-nowrap"
            >
              <Plus className={`w-3.5 h-3.5 ${creatingLink ? 'animate-pulse' : ''}`} />
              <span>{creatingLink ? 'Adding...' : 'Add Manual Link'}</span>
            </button>
          </div>
        </form>
      </Card>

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
                description="Poll Cisco devices with CDP/LLDP enabled, run demo simulation, or add a manual link above."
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
                    <th className="py-2 pr-4 text-right">Last Seen</th>
                    <th className="py-2 text-right">Actions</th>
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
                      <td className="py-2.5 pr-4 text-right text-slate-500">
                        {formatRelativeTime(lnk.last_seen)}
                      </td>
                      <td className="py-2.5 text-right">
                        {lnk.protocol === 'manual' ? (
                          <button
                            type="button"
                            onClick={() => void handleDeleteLink(lnk.id)}
                            disabled={deletingLinkId === lnk.id}
                            aria-label={`Delete manual link ${lnk.source_device} ${lnk.source_interface} to ${lnk.target_device}`}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded-md border border-rose-500/30 bg-rose-500/10 hover:bg-rose-500/20 disabled:opacity-50 text-[11px] font-semibold text-rose-300 transition-colors cursor-pointer whitespace-nowrap"
                          >
                            <Trash2 className="w-3 h-3" />
                            <span>{deletingLinkId === lnk.id ? 'Removing...' : 'Delete'}</span>
                          </button>
                        ) : (
                          <span className="text-slate-600">--</span>
                        )}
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
