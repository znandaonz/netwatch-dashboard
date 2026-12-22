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
    <div className="flex flex-col h-full bg-black border-r border-white/20 select-none">
      {/* Brand header */}
      <div className="h-16 px-4 border-b border-white/20 flex items-center justify-between gap-2 shrink-0">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-sm bg-nvidia flex items-center justify-center text-black shrink-0">
            <Activity className="w-4 h-4" />
          </div>
          {(!collapsed || isMobile) && (
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-tight text-white truncate">
                NetPulse NOC
              </div>
              <div className="text-[10px] text-noc-muted uppercase tracking-wider">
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
            className="min-h-10 min-w-10 p-2 rounded-sm text-noc-muted hover:text-white hover:bg-white/10"
          >
            <X className="w-4 h-4" />
          </button>
        ) : (
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="min-h-10 min-w-10 p-2 rounded-sm text-noc-muted hover:text-white hover:bg-white/10 transition-colors"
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
              className={`w-full min-h-11 flex items-center gap-3 px-3 py-2.5 rounded-sm text-left transition-colors relative ${
                active
                  ? 'bg-nvidia/10 text-nvidia border-l-2 border-y border-r border-l-nvidia border-y-white/15 border-r-white/15'
                  : 'text-noc-muted hover:text-white hover:bg-white/5 border border-transparent'
              }`}
            >
              <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-nvidia' : 'text-noc-muted'}`} />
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
                    ? 'bg-rose-950 text-rose-200 border border-rose-500/50'
                      : 'bg-amber-950 text-amber-200 border border-amber-500/50'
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
      <div className="p-3 border-t border-white/20">
        {collapsed && !isMobile ? (
          <div className="flex flex-col items-center gap-2 py-1">
            <span
              title={apiConnected ? 'Flask Backend Connected' : 'Backend Unreachable'}
              className={`w-2.5 h-2.5 rounded-full ${
                apiConnected ? 'bg-nvidia' : 'bg-rose-500'
              }`}
            />
          </div>
        ) : (
          <div className="p-3 rounded-sm bg-noc-surface border border-white/15 space-y-2 text-xs">
            <div className="flex items-center justify-between">
              <span className="text-slate-400 font-medium">Flask Collector</span>
              <span
                className={`font-mono font-semibold flex items-center gap-1.5 ${
                  apiConnected ? 'text-nvidia' : 'text-rose-400'
                }`}
              >
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    apiConnected ? 'bg-nvidia' : 'bg-rose-400'
                  }`}
                />
                {apiConnected ? 'ONLINE' : 'ERROR'}
              </span>
            </div>

            {overview && (
              <>
                <div className="flex items-center justify-between text-slate-400">
                  <span>Telemetry Mix</span>
                  <span className="text-white tabular-nums">
                    <span className="text-nvidia">{overview.live_devices}L</span>
                    <span className="text-noc-muted mx-1">/</span>
                    <span className="text-amber-400">{overview.simulated_devices}S</span>
                  </span>
                </div>
                <div className="flex items-center justify-between text-slate-400">
                  <span>Poll Interval</span>
                  <span className="text-white tabular-nums">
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
