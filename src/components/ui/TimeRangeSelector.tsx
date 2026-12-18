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
      className="inline-flex items-center p-0.5 rounded-lg bg-[#090d16] border border-slate-800"
    >
      {OPTIONS.map((opt) => {
        const active = value === opt.key;
        return (
          <button
            key={opt.key}
            type="button"
            onClick={() => onChange(opt.key)}
            className={`px-2.5 py-1 text-[11px] font-mono font-medium rounded-md transition-colors ${
              active
                ? 'bg-slate-800 text-sky-300 shadow-sm'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            {opt.label}
          </button>
        );
      })}
    </div>
  );
}
