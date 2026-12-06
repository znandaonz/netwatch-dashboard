import {
  Activity,
  Bell,
  ChevronLeft,
  ChevronRight,
  GitFork,
  LayoutDashboard,
  LineChart,
  Server,
  X,
} from 'lucide-react';
import type {FleetOverview, NavSection} from '../../types/noc';

interface SidebarProps {
  activeSection: NavSection;
  onSelectSection: (section: NavSection) => void;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  overview: FleetOverview | null;
  apiConnected: boolean;
}

const NAV_ITEMS: {
  id: NavSection;
  label: string;
  description: string;
  icon: typeof LayoutDashboard;
}[] = [
  {id: 'overview', label: 'NOC Overview', description: 'Health, traffic & incidents', icon: LayoutDashboard},
  {id: 'devices', label: 'Devices', description: 'Inventory & status matrix', icon: Server},
  {id: 'topology', label: 'Topology', description: 'CDP / LLDP neighbor map', icon: GitFork},
  {id: 'analytics', label: 'Analytics', description: 'Time-series & interfaces', icon: LineChart},
  {id: 'alerts', label: 'Alerts & Events', description: 'Incidents & audit log', icon: Bell},
];

export function Sidebar({
  activeSection,
  onSelectSection,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  overview,
  apiConnected,
}: SidebarProps) {
  const activeAlerts = overview?.alerts.active_total ?? 0;
  const criticalAlerts = overview?.alerts.critical ?? 0;

  const renderContent = (isMobile = false) => (
    <div className="flex flex-col h-full bg-[#0c121e] border-r border-slate-800/90 select-none">
      {/* Brand header */}
      <div className="h-16 px-4 border-b border-slate-800/80 flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-lg bg-sky-500/15 border border-sky-500/30 flex items-center justify-center text-sky-400 shrink-0">
            <Activity className="w-4 h-4" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-tight text-slate-50 truncate">
                NetPulse NOC
              </div>
              <div className="text-[10px] font-mono text-slate-400 uppercase tracking-wider">
                Observability v2.0
              </div>
            </div>
          )}
        </div>

        {isMobile ? (
          <button
            type="button"
            onClick={onCloseMobile}
            aria-label="Close navigation menu"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800/70"
          >
            <X className="w-4 h-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800/70 transition-colors"
          >
            {collapsed ? (
              <ChevronRight className="w-4 h-4" />
            ) : (
              <ChevronLeft className="w-4 h-4" />
            )}
          </button>
        )}
      </div>

      {/* Navigation items */}
      <nav aria-label="Primary NOC navigation" className="flex-1 px-2.5 py-4 space-y-1 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeSection === item.id;
          const showAlertCount = item.id === 'alerts' && activeAlerts > 0;

          return (
            <button
              key={item.id}
              type="button"
              onClick={() => {
                onSelectSection(item.id);
                if (isMobile) onCloseMobile();
              }}
              title={collapsed && !isMobile ? item.label : undefined}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-left transition-colors relative ${
                active
                  ? 'bg-sky-500/12 text-sky-300 border border-sky-500/25'
                  : 'text-slate-400 hover:text-slate-100 hover:bg-slate-800/50 border border-transparent'
              }`}
            >
              <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-sky-400' : 'text-slate-400'}`} />
              {(!collapsed || isMobile) && (
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-semibold truncate">{item.label}</div>
                  <div className="text-[10px] text-slate-500 truncate">{item.description}</div>
                </div>
              )}
              {showAlertCount && (
                <span
                  className={`px-1.5 py-0.5 rounded text-[10px] font-mono font-semibold tabular-nums shrink-0 ${
                    criticalAlerts > 0
                      ? 'bg-rose-500/20 text-rose-300 border border-rose-500/30'
                      : 'bg-amber-500/20 text-amber-300 border border-amber-500/30'
                  } ${collapsed && !isMobile ? 'absolute top-1.5 right-1.5 px-1 py-0' : ''}`}
                >
                  {activeAlerts}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {/* Backend & Telemetry Provenance Footer */}
      <div className="p-3 border-t border-slate-800/80">
        {collapsed && !isMobile ? (
          <div className="flex flex-col items-center gap-2 py-1">
            <span
              title={apiConnected ? 'Flask Backend Connected' : 'Backend Unreachable'}
              className={`w-2.5 h-2.5 rounded-full ${
                apiConnected ? 'bg-emerald-400' : 'bg-rose-500'
              }`}
            />
          </div>
        ) : (
          <div className="p-3 rounded-lg bg-[#090d16] border border-slate-800/80 space-y-2 text-[11px]">
            <div className="flex items-center justify-between">
              <span className="text-slate-400 font-medium">Flask Collector</span>
              <span
                className={`font-mono font-semibold flex items-center gap-1.5 ${
                  apiConnected ? 'text-emerald-400' : 'text-rose-400'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    apiConnected ? 'bg-emerald-400' : 'bg-rose-400'
                  }`}
                />
                {apiConnected ? 'ONLINE' : 'ERROR'}
              </span>
            </div>

            {overview && (
              <>
                <div className="flex items-center justify-between text-slate-400">
                  <span>Telemetry Mix</span>
                  <span className="font-mono text-slate-200">
                    <span className="text-emerald-400">{overview.live_devices}L</span>
                    <span className="text-slate-600 mx-1">/</span>
                    <span className="text-amber-400">{overview.simulated_devices}S</span>
                  </span>
                </div>
                <div className="flex items-center justify-between text-slate-400">
                  <span>Poll Interval</span>
                  <span className="font-mono text-slate-300">
                    {overview.poll_interval_seconds}s
                  </span>
                </div>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop persistent rail */}
      <aside
        className={`hidden lg:block shrink-0 transition-all duration-200 ${
          collapsed ? 'w-[72px]' : 'w-64'
        }`}
      >
        <div className="sticky top-0 h-screen">{renderContent(false)}</div>
      </aside>

      {/* Mobile slide-over drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-black/70 backdrop-blur-xs"
            onClick={onCloseMobile}
          />
          <div className="relative w-72 max-w-[85vw] h-full z-10">{renderContent(true)}</div>
        </div>
      )}
    </>
  );
}
