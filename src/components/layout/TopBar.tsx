import {Menu, RefreshCw, Search, Radio} from 'lucide-react';
import type {FleetOverview, NavSection} from '../../types/noc';

interface TopBarProps {
  activeSection: NavSection;
  searchQuery: string;
  onSearchChange: (q: string) => void;
  countdown: number;
  isPollingNow: boolean;
  onPollNow: () => void;
  onOpenMobileMenu: () => void;
  overview: FleetOverview | null;
}

const SECTION_META: Record<NavSection, {title: string; subtitle: string}> = {
  overview: {
    title: 'Network Operations Overview',
    subtitle: 'Real-time fleet health, bandwidth, latency, and active incidents',
  },
  devices: {
    title: 'Device Inventory & Telemetry',
    subtitle: 'Managed routers, switches, and gateways via ICMP / SSH / SNMP',
  },
  topology: {
    title: 'Discovered Layer-2 / Layer-3 Topology',
    subtitle: 'CDP and LLDP neighbor adjacency table & link health',
  },
  analytics: {
    title: 'Performance & Interface Analytics',
    subtitle: 'Historical CPU, memory, latency, and per-interface throughput',
  },
  alerts: {
    title: 'Alerts & NOC Event Timeline',
    subtitle: 'Threshold violations, device outages, acknowledgments, and recovery logs',
  },
};

export function TopBar({
  activeSection,
  searchQuery,
  onSearchChange,
  countdown,
  isPollingNow,
  onPollNow,
  onOpenMobileMenu,
  overview,
}: TopBarProps) {
  const meta = SECTION_META[activeSection];

  const liveCount = overview?.live_devices ?? 0;
  const simCount = overview?.simulated_devices ?? 0;

  let modeLabel = 'AWAITING TELEMETRY';
  let modeStyle = 'border-white/20 bg-white/5 text-noc-muted';
  if (overview && overview.total_devices > 0) {
    if (liveCount > 0 && simCount === 0) {
      modeLabel = `LIVE TELEMETRY (${liveCount})`;
      modeStyle = 'border-nvidia/40 bg-nvidia/10 text-nvidia';
    } else if (simCount > 0 && liveCount === 0) {
      modeLabel = `SIMULATED DEMO (${simCount})`;
      modeStyle = 'border-white/20 bg-white/5 text-noc-muted';
    } else {
      modeLabel = `HYBRID: ${liveCount} LIVE · ${simCount} SIM`;
      modeStyle = 'border-white/20 bg-white/5 text-white';
    }
  }

  return (
    <header className="sticky top-0 z-30 min-h-16 px-3 sm:px-6 border-b border-white/20 bg-black flex items-center justify-between gap-3 sm:gap-4">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="lg:hidden min-h-11 min-w-11 p-2 rounded-sm border border-white/25 bg-noc-surface text-noc-muted hover:text-white shrink-0"
        >
          <Menu className="w-4 h-4" />
        </button>

        <div className="min-w-0">
          <h1 className="text-sm sm:text-base font-bold tracking-tight text-white truncate">
            {meta.title}
          </h1>
          <p className="hidden sm:block text-xs text-noc-muted truncate">
            {meta.subtitle}
          </p>
        </div>
      </div>

      <div className="flex items-center gap-2.5 sm:gap-3 shrink-0">
        {/* Explicit telemetry source pill */}
        <div
          className={`hidden xl:inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-sm border text-[11px] font-bold tracking-wide whitespace-nowrap ${modeStyle}`}
        >
          <Radio className="w-3 h-3 shrink-0" />
          <span>{modeLabel}</span>
        </div>

        {/* Quick device search */}
        <div className="relative hidden md:block w-44 lg:w-52">
          <Search className="w-3.5 h-3.5 text-noc-muted absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => onSearchChange(e.target.value)}
            placeholder="Filter hostname or IP..."
            aria-label="Filter devices by hostname or IP"
            className="noc-field w-full pl-8 pr-3 py-2 text-sm placeholder:text-noc-muted transition-colors"
          />
        </div>

        {/* Refresh countdown */}
        <div
          title="Dashboard auto-refresh countdown"
          className="hidden sm:flex items-center gap-1.5 px-2.5 py-2 rounded-sm border border-white/20 bg-noc-surface text-xs tabular-nums text-noc-muted"
        >
          <span className="w-1.5 h-1.5 rounded-full bg-nvidia" />
          <span>{countdown}s</span>
        </div>

        {/* Poll Now CTA */}
        <button
          type="button"
          onClick={onPollNow}
          disabled={isPollingNow}
          className="noc-button-primary inline-flex items-center justify-center gap-1.5 px-4 py-2 text-sm hover:bg-nvidia-pressed hover:border-nvidia-pressed disabled:opacity-60 transition-colors cursor-pointer disabled:cursor-not-allowed whitespace-nowrap shrink-0"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${isPollingNow ? 'animate-spin' : ''}`} />
          <span>{isPollingNow ? 'Polling...' : 'Poll Now'}</span>
        </button>
      </div>
    </header>
  );
}
