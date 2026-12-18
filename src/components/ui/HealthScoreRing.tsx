import {getHealthTier} from '../../utils/format';

interface HealthScoreRingProps {
  score: number | null;
  size?: number;
}

export function HealthScoreRing({score, size = 76}: HealthScoreRingProps) {
  const clamped = score === null ? 0 : Math.max(0, Math.min(100, score));
  const strokeWidth = 6;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;
  const tier = getHealthTier(clamped);

  return (
    <div className="relative inline-flex items-center justify-center shrink-0" style={{width: size, height: size}}>
      <svg width={size} height={size} className="-rotate-90">
        {score !== null && <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="rgba(30, 41, 59, 0.9)"
          strokeWidth={strokeWidth}
        />}
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={tier.stroke}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={offset}
          className="transition-all duration-500 ease-out"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center leading-none">
        <span className="text-lg font-bold font-mono tabular-nums text-slate-50">
          {score === null ? '--' : Math.round(clamped)}
        </span>
        <span className="text-[9px] font-mono uppercase tracking-wider text-slate-400 mt-0.5">
          {score === null ? 'NO DATA' : '/ 100'}
        </span>
      </div>
    </div>
  );
}
