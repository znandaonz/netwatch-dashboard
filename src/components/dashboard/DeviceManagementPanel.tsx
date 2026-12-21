import {Archive, Check, Pencil, Plus, RotateCcw, Server, X} from 'lucide-react';
import {type FormEvent, useEffect, useMemo, useState} from 'react';
import {nocApi, type DeviceManagementInput} from '../../api/client';
import type {DeviceDetailResponse, DevicePoll} from '../../types/noc';
import {Card, CardHeader} from '../ui/Card';
import {EmptyState} from '../ui/EmptyState';

interface DeviceManagementPanelProps {
  devices: DevicePoll[];
  onChanged: () => Promise<void>;
  onArchived: (deviceName: string) => void;
}

interface DeviceForm {
  name: string;
  hostname: string;
  ip: string;
  role: DeviceManagementInput['role'];
  vendor: string;
  deviceType: DeviceManagementInput['device_type'];
  description: string;
  snmpEnabled: boolean;
  snmpPort: string;
  snmpCommunityEnv: string;
  sshEnabled: boolean;
  sshPort: string;
  sshUsername: string;
  sshPasswordEnv: string;
}

const emptyForm: DeviceForm = {
  name: '',
  hostname: '',
  ip: '',
  role: 'router',
  vendor: 'Cisco',
  deviceType: 'cisco_ios',
  description: '',
  snmpEnabled: false,
  snmpPort: '161',
  snmpCommunityEnv: '',
  sshEnabled: false,
  sshPort: '22',
  sshUsername: '',
  sshPasswordEnv: '',
};

const roles: DeviceManagementInput['role'][] = ['router', 'switch', 'firewall', 'server', 'gateway'];
const vendors = ['Cisco', 'MikroTik', 'Fortinet', 'Linux', 'Other'];

function isHostInput(value: string): boolean {
  const host = value.trim();
  if (!host || host.length > 253 || host.startsWith('-')) return false;
  if (/^[0-9.]+$/.test(host)) {
    const octets = host.split('.');
    return octets.length === 4 && octets.every((part) => /^\d{1,3}$/.test(part) && Number(part) <= 255);
  }
  if (host.includes(':')) return /^[0-9a-fA-F:]+$/.test(host) && host.includes(':');
  return host.split('.').every((label) =>
    label.length > 0 && label.length <= 63 && /^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$/.test(label),
  );
}

function validPort(value: string): boolean {
  const port = Number(value);
  return Number.isInteger(port) && port >= 1 && port <= 65535;
}

function validEnvironmentKey(value: string): boolean {
  return !value || /^[A-Za-z_][A-Za-z0-9_]*$/.test(value);
}

function inputClass(hasError = false): string {
  return `w-full rounded-lg border bg-[#090d16] px-3 py-2 text-xs text-slate-100 outline-none transition-colors placeholder:text-slate-600 focus:border-sky-500 ${
    hasError ? 'border-rose-500/70' : 'border-slate-700'
  }`;
}

export function DeviceManagementPanel({devices, onChanged, onArchived}: DeviceManagementPanelProps) {
  const [archivedDevices, setArchivedDevices] = useState<DevicePoll[]>([]);
  const [loadingArchived, setLoadingArchived] = useState(true);
  const [showArchived, setShowArchived] = useState(false);
  const [dialogOpen, setDialogOpen] = useState(false);
  const [editingName, setEditingName] = useState<string | null>(null);
  const [form, setForm] = useState<DeviceForm>(emptyForm);
  const [saving, setSaving] = useState(false);
  const [loadingEdit, setLoadingEdit] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{message: string; kind: 'success' | 'warning'} | null>(null);

  const allRows = useMemo(() => [...devices, ...archivedDevices], [devices, archivedDevices]);

  const loadArchivedDevices = async () => {
    setLoadingArchived(true);
    try {
      const inventory = await nocApi.getDeviceInventory(true);
      setArchivedDevices(inventory.filter((device) => device.archived));
    } catch (err) {
      setFeedback({
        kind: 'warning',
        message: err instanceof Error ? err.message : 'Could not load archived devices.',
      });
    } finally {
      setLoadingArchived(false);
    }
  };

  useEffect(() => {
    void loadArchivedDevices();
  }, []);

  const openAdd = () => {
    setEditingName(null);
    setForm(emptyForm);
    setFormError(null);
    setDialogOpen(true);
  };

  const openEdit = async (deviceName: string) => {
    setLoadingEdit(true);
    setFormError(null);
    setEditingName(deviceName);
    try {
      const result: DeviceDetailResponse = await nocApi.getDeviceDetail(deviceName);
      const device = result.device;
      setForm({
        name: device.name,
        hostname: device.hostname || device.name,
        ip: device.ip,
        role: device.role as DeviceManagementInput['role'],
        vendor: device.vendor || 'Other',
        deviceType: device.device_type === 'linux' ? 'linux' : 'cisco_ios',
        description: device.description || '',
        snmpEnabled: device.snmp_enabled,
        snmpPort: String(device.snmp_port || 161),
        snmpCommunityEnv: device.snmp_community_env || '',
        sshEnabled: device.ssh_enabled,
        sshPort: String(device.ssh_port || 22),
        sshUsername: device.ssh_username || '',
        sshPasswordEnv: device.ssh_password_env || '',
      });
      setDialogOpen(true);
    } catch (err) {
      setFeedback({kind: 'warning', message: err instanceof Error ? err.message : 'Could not load device details.'});
      setEditingName(null);
    } finally {
      setLoadingEdit(false);
    }
  };

  const validate = (): string | null => {
    if (!editingName && (!form.name.trim() || form.name.trim().length > 64)) {
      return 'Device name is required and must be 64 characters or fewer.';
    }
    if (editingName && (!form.hostname.trim() || form.hostname.trim().length > 253)) {
      return 'Hostname is required and must be 253 characters or fewer.';
    }
    if (!isHostInput(form.ip)) return 'Enter a valid IPv4/IPv6 address or hostname.';
    const name = editingName ?? form.name.trim();
    const duplicateName = allRows.find(
      (device) => device.device_name.toLowerCase() === name.toLowerCase() && device.device_name !== editingName,
    );
    if (duplicateName) return `A device named “${duplicateName.device_name}” already exists. Restore it or choose another name.`;
    const duplicateIp = allRows.find(
      (device) => device.device_ip.toLowerCase() === form.ip.trim().toLowerCase() && device.device_name !== editingName && !device.archived,
    );
    if (duplicateIp) return `That target is already assigned to “${duplicateIp.device_name}”.`;
    if (!validPort(form.snmpPort)) return 'SNMP port must be an integer from 1 to 65535.';
    if (!validPort(form.sshPort)) return 'SSH port must be an integer from 1 to 65535.';
    if (form.description.length > 500) return 'Description must be 500 characters or fewer.';
    if (!validEnvironmentKey(form.snmpCommunityEnv) || !validEnvironmentKey(form.sshPasswordEnv)) {
      return 'Credential environment variable names may contain letters, numbers, and underscores only.';
    }
    return null;
  };

  const toPayload = (): DeviceManagementInput => ({
    ...(!editingName ? {name: form.name.trim()} : {}),
    hostname: editingName ? form.hostname.trim() : form.name.trim(),
    ip: form.ip.trim(),
    role: form.role,
    vendor: form.vendor.trim() || 'Other',
    device_type: form.vendor === 'Linux' ? 'linux' : form.deviceType,
    poll_mode: 'live',
    description: form.description.trim() || null,
    ssh_enabled: form.sshEnabled,
    ssh_port: Number(form.sshPort),
    ssh_username: form.sshUsername.trim() || null,
    ssh_password_env: form.sshPasswordEnv.trim() || null,
    snmp_enabled: form.snmpEnabled,
    snmp_version: '2c',
    snmp_port: Number(form.snmpPort),
    snmp_community_env: form.snmpCommunityEnv.trim() || null,
  });

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const validationError = validate();
    if (validationError) {
      setFormError(validationError);
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      if (editingName) {
        await nocApi.updateDevice(editingName, toPayload());
        setFeedback({kind: 'success', message: `Updated ${editingName}.`});
      } else {
        const created = await nocApi.createDevice(toPayload());
        let suffix = '';
        try {
          const firstPoll = await nocApi.triggerDevicePoll(created.name);
          suffix = firstPoll.data_source === 'simulated'
            ? ' The backend is currently returning clearly labeled simulated telemetry.'
            : firstPoll.reachable === false
              ? ' The device is saved, but its first poll reports it unreachable.'
              : '';
        } catch {
          suffix = ' The device was saved, but its first poll could not be completed.';
        }
        setFeedback({kind: 'success', message: `Added ${created.name}.${suffix}`});
      }
      setDialogOpen(false);
      await onChanged();
      await loadArchivedDevices();
    } catch (err) {
      setFormError(err instanceof Error ? err.message : 'The device could not be saved.');
    } finally {
      setSaving(false);
    }
  };

  const archive = async (device: DevicePoll) => {
    const confirmed = window.confirm(
      `Archive ${device.device_name} (${device.device_ip}) from active monitoring? Historical telemetry, alerts, and topology links will be preserved.`,
    );
    if (!confirmed) return;
    setFeedback(null);
    try {
      await nocApi.archiveDevice(device.device_name);
      onArchived(device.device_name);
      await onChanged();
      await loadArchivedDevices();
      setFeedback({kind: 'success', message: `${device.device_name} was archived. Its history is preserved.`});
    } catch (err) {
      setFeedback({kind: 'warning', message: err instanceof Error ? err.message : 'The device could not be archived.'});
    }
  };

  const restore = async (device: DevicePoll) => {
    setFeedback(null);
    try {
      await nocApi.restoreDevice(device.device_name);
      await onChanged();
      await loadArchivedDevices();
      setFeedback({kind: 'success', message: `${device.device_name} was restored to active inventory.`});
    } catch (err) {
      setFeedback({kind: 'warning', message: err instanceof Error ? err.message : 'The device could not be restored.'});
    }
  };

  const visibleRows = showArchived ? [...devices, ...archivedDevices] : devices;

  return (
    <>
      <Card>
        <CardHeader
          title="Device Inventory"
          subtitle="Manage monitored nodes and preserve history when archiving"
          icon={<Server className="w-4 h-4" />}
          right={
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setShowArchived((value) => !value)}
                className="px-3 py-2 rounded-lg border border-slate-700 text-xs text-slate-300 hover:text-slate-100 hover:border-slate-600 transition-colors"
              >
                {showArchived ? 'Hide archived' : 'Show archived'}
              </button>
              <button
                type="button"
                onClick={openAdd}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-xs font-semibold text-slate-950 transition-colors"
              >
                <Plus className="w-3.5 h-3.5" /> Add Device
              </button>
            </div>
          }
        />
        {feedback && (
          <div
            role={feedback.kind === 'warning' ? 'alert' : 'status'}
            className={`mx-4 mt-4 rounded-lg border px-3 py-2 text-xs ${feedback.kind === 'success' ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-200' : 'border-amber-500/30 bg-amber-500/10 text-amber-200'}`}
          >
            {feedback.message}
          </div>
        )}
        <div className="p-4">
          {loadingEdit ? (
            <div className="h-12 rounded-lg bg-slate-800/50 animate-pulse" />
          ) : visibleRows.length === 0 ? (
            <EmptyState
              title={showArchived && loadingArchived ? 'Loading inventory…' : 'No devices in inventory'}
              description={showArchived && loadingArchived ? 'Loading archived device records.' : 'Add a device to begin monitoring your network.'}
              action={<button type="button" onClick={openAdd} className="text-xs font-semibold text-sky-300 hover:text-sky-200">Add your first device</button>}
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[620px] text-left text-xs">
                <thead className="border-b border-slate-800 text-[10px] font-mono uppercase tracking-wide text-slate-500">
                  <tr>
                    <th className="py-2.5 pr-4 font-medium">Device</th>
                    <th className="py-2.5 pr-4 font-medium">Role / Vendor</th>
                    <th className="py-2.5 pr-4 font-medium">Monitoring</th>
                    <th className="py-2.5 pr-3 font-medium text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {visibleRows.map((device) => (
                    <tr key={`${device.device_name}-${device.archived ? 'archived' : 'active'}`} className="hover:bg-slate-800/20">
                      <td className="py-3 pr-4">
                        <div className="font-semibold text-slate-100">{device.device_name}</div>
                        <div className="mt-0.5 font-mono text-[11px] text-slate-400">{device.device_ip}</div>
                      </td>
                      <td className="py-3 pr-4">
                        <span className="capitalize text-slate-200">{device.role || 'router'}</span>
                        <span className="text-slate-600 mx-1.5">·</span>
                        <span className="text-slate-400">{device.vendor || 'Unknown'}</span>
                      </td>
                      <td className="py-3 pr-4">
                        {device.archived ? (
                          <span className="text-amber-300">Archived</span>
                        ) : (
                          <span className="text-slate-300">{device.data_source === 'simulated' ? 'Simulation' : 'Live'} · {device.freshness_status || 'unknown'}</span>
                        )}
                      </td>
                      <td className="py-3 pr-3 text-right whitespace-nowrap">
                        {device.archived ? (
                          <button
                            type="button"
                            onClick={() => void restore(device)}
                            className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[11px] font-medium text-emerald-300 hover:bg-emerald-500/10"
                          >
                            <RotateCcw className="h-3.5 w-3.5" /> Restore
                          </button>
                        ) : (
                          <div className="inline-flex items-center gap-1">
                            <button
                              type="button"
                              onClick={() => void openEdit(device.device_name)}
                              className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[11px] font-medium text-sky-300 hover:bg-sky-500/10"
                            >
                              <Pencil className="h-3.5 w-3.5" /> Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => void archive(device)}
                              className="inline-flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-[11px] font-medium text-rose-300 hover:bg-rose-500/10"
                            >
                              <Archive className="h-3.5 w-3.5" /> Archive
                            </button>
                          </div>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </Card>

      {dialogOpen && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm"
          role="presentation"
          onMouseDown={(event) => {
            if (event.target === event.currentTarget && !saving) setDialogOpen(false);
          }}
        >
          <section
            role="dialog"
            aria-modal="true"
            aria-labelledby="device-form-title"
            className="w-full max-w-2xl max-h-[92vh] overflow-y-auto rounded-xl border border-slate-700 bg-[#0f1623] shadow-2xl"
          >
            <header className="sticky top-0 z-10 flex items-center justify-between gap-3 border-b border-slate-800 bg-[#0f1623] px-5 py-4">
              <div>
                <h2 id="device-form-title" className="text-sm font-semibold text-slate-100">{editingName ? 'Edit device' : 'Add network device'}</h2>
                <p className="mt-1 text-[11px] text-slate-400">Required fields are marked with <span className="text-rose-300">*</span>.</p>
              </div>
              <button type="button" onClick={() => setDialogOpen(false)} disabled={saving} aria-label="Close dialog" className="rounded-md p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100 disabled:opacity-40">
                <X className="h-4 w-4" />
              </button>
            </header>
            <form onSubmit={(event) => void submit(event)} className="space-y-5 p-5">
              {formError && <div role="alert" className="rounded-lg border border-rose-500/35 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">{formError}</div>}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                {!editingName && (
                  <label className="space-y-1.5">
                    <span className="block text-[11px] font-medium text-slate-300">Device name <span className="text-rose-300">*</span></span>
                    <input autoFocus maxLength={64} value={form.name} onChange={(event) => setForm({...form, name: event.target.value})} className={inputClass()} placeholder="Core-Router-01" />
                  </label>
                )}
                {editingName && (
                  <label className="space-y-1.5">
                    <span className="block text-[11px] font-medium text-slate-300">Hostname <span className="text-rose-300">*</span></span>
                    <input maxLength={253} value={form.hostname} onChange={(event) => setForm({...form, hostname: event.target.value})} className={inputClass()} placeholder="core-router-01" />
                    <span className="block text-[10px] text-slate-500">Inventory key “{editingName}” stays fixed to keep historical records linked.</span>
                  </label>
                )}
                <label className="space-y-1.5">
                  <span className="block text-[11px] font-medium text-slate-300">IP address or hostname <span className="text-rose-300">*</span></span>
                  <input value={form.ip} onChange={(event) => setForm({...form, ip: event.target.value})} className={inputClass()} placeholder="10.10.1.1" autoComplete="off" />
                  <span className="block text-[10px] text-slate-500">Resolved addresses must be inside the configured CIDR allowlist.</span>
                </label>
                <label className="space-y-1.5">
                  <span className="block text-[11px] font-medium text-slate-300">Device type <span className="text-rose-300">*</span></span>
                  <select value={form.role} onChange={(event) => setForm({...form, role: event.target.value as DeviceForm['role']})} className={inputClass()}>
                    {roles.map((role) => <option key={role} value={role}>{role[0].toUpperCase() + role.slice(1)}</option>)}
                  </select>
                </label>
                <label className="space-y-1.5">
                  <span className="block text-[11px] font-medium text-slate-300">Vendor <span className="text-rose-300">*</span></span>
                  <select value={form.vendor} onChange={(event) => setForm({...form, vendor: event.target.value, deviceType: event.target.value === 'Linux' ? 'linux' : 'cisco_ios', sshEnabled: event.target.value === 'Cisco' || event.target.value === 'Linux' ? form.sshEnabled : false})} className={inputClass()}>
                    {vendors.map((vendor) => <option key={vendor} value={vendor}>{vendor}</option>)}
                  </select>
                </label>
                <label className="space-y-1.5">
                  <span className="block text-[11px] font-medium text-slate-300">Description <span className="text-slate-500">(optional)</span></span>
                  <input maxLength={500} value={form.description} onChange={(event) => setForm({...form, description: event.target.value})} className={inputClass()} placeholder="Core routing for the lab network" />
                </label>
              </div>

              <fieldset className="space-y-3 rounded-lg border border-slate-800 bg-[#0b101b] p-4">
                <legend className="px-1 text-[11px] font-semibold text-slate-200">Monitoring protocols</legend>
                <label className="flex items-start gap-2.5 text-xs text-slate-300">
                  <input type="checkbox" checked disabled className="mt-0.5 accent-sky-400" />
                  <span><strong className="font-medium text-slate-100">ICMP</strong><span className="block text-[10px] text-slate-500">Always used for live reachability and latency.</span></span>
                </label>
                <label className="flex items-start gap-2.5 text-xs text-slate-300">
                  <input type="checkbox" checked={form.snmpEnabled} onChange={(event) => setForm({...form, snmpEnabled: event.target.checked})} className="mt-0.5 accent-sky-400" />
                  <span><strong className="font-medium text-slate-100">SNMP v2c</strong><span className="block text-[10px] text-slate-500">Community values remain in server environment variables.</span></span>
                </label>
                {form.snmpEnabled && (
                  <div className="grid grid-cols-1 gap-3 pl-6 sm:grid-cols-2">
                    <label className="space-y-1"><span className="text-[10px] text-slate-400">SNMP port</span><input inputMode="numeric" value={form.snmpPort} onChange={(event) => setForm({...form, snmpPort: event.target.value})} className={inputClass()} /></label>
                    <label className="space-y-1"><span className="text-[10px] text-slate-400">Community env var <span className="text-slate-500">(optional)</span></span><input value={form.snmpCommunityEnv} onChange={(event) => setForm({...form, snmpCommunityEnv: event.target.value})} className={inputClass()} placeholder="Uses SNMP_COMMUNITY when blank" /></label>
                  </div>
                )}
                <label className="flex items-start gap-2.5 text-xs text-slate-300">
                  <input type="checkbox" checked={form.sshEnabled} onChange={(event) => setForm({...form, sshEnabled: event.target.checked})} disabled={form.vendor !== 'Cisco' && form.vendor !== 'Linux'} className="mt-0.5 accent-sky-400 disabled:opacity-40" />
                  <span><strong className="font-medium text-slate-100">SSH</strong><span className="block text-[10px] text-slate-500">Supported collectors: Cisco IOS and Linux. Passwords are read from server environment variables.</span></span>
                </label>
                {form.sshEnabled && (
                  <div className="grid grid-cols-1 gap-3 pl-6 sm:grid-cols-2">
                    <label className="space-y-1"><span className="text-[10px] text-slate-400">SSH port</span><input inputMode="numeric" value={form.sshPort} onChange={(event) => setForm({...form, sshPort: event.target.value})} className={inputClass()} /></label>
                    <label className="space-y-1"><span className="text-[10px] text-slate-400">SSH username <span className="text-slate-500">(optional)</span></span><input value={form.sshUsername} onChange={(event) => setForm({...form, sshUsername: event.target.value})} className={inputClass()} placeholder="Uses CISCO_SSH_USERNAME when blank" /></label>
                    <label className="space-y-1 sm:col-span-2"><span className="text-[10px] text-slate-400">Password env var <span className="text-slate-500">(optional)</span></span><input value={form.sshPasswordEnv} onChange={(event) => setForm({...form, sshPasswordEnv: event.target.value})} className={inputClass()} placeholder="Uses CISCO_SSH_PASSWORD when blank" /></label>
                  </div>
                )}
                {form.vendor !== 'Cisco' && form.vendor !== 'Linux' && <p className="pl-6 text-[10px] text-amber-300">SSH collection is not configured for this vendor. ICMP and SNMP remain available.</p>}
              </fieldset>

              <div className="flex flex-wrap items-center justify-end gap-2 border-t border-slate-800 pt-4">
                <button type="button" disabled={saving} onClick={() => setDialogOpen(false)} className="rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-300 hover:bg-slate-800 disabled:opacity-40">Cancel</button>
                <button type="submit" disabled={saving} className="inline-flex items-center gap-1.5 rounded-lg bg-sky-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-sky-400 disabled:cursor-wait disabled:opacity-60">
                  {saving ? <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-slate-900/30 border-t-slate-900" /> : <Check className="h-3.5 w-3.5" />}
                  {saving ? 'Saving…' : editingName ? 'Save changes' : 'Add device'}
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </>
  );
}
