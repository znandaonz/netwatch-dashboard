import type {TimeRangeKey} from '../../types/noc';

interface TimeRangeSelectorProps {
  value: TimeRangeKey;
  onChange: (next: TimeRangeKey) => void;
}

const OPTIONS: {key: TimeRangeKey; label: string}[] = [
  {key: '15m', label: '15m'},
  {key: '1h', label: '1h'},
  {key: '6h', label: '6h'},
  {key: '24h', label: '24h'},
];

export function TimeRangeSelector({value, onChange}: TimeRangeSelectorProps) {
  return (
    <div
      role="group"
      aria-label="Select chart time range"
      className="inline-flex items-center gap-1 rounded-sm border border-white/20 bg-noc-surface p-1"
    >
      {OPTIONS.map((opt) => {
        const active = value === opt.key;
        return (
          <button
            key={opt.key}
            type="button"
            onClick={() => onChange(opt.key)}
            className={`noc-tab px-3 py-2 text-xs font-bold transition-colors ${
              active
                ? 'bg-nvidia text-black'
                : 'text-noc-muted hover:text-white'
            }`}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
