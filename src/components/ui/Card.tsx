import type {ReactNode} from 'react';

interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({children, className = ''}: CardProps) {
  return (
    <section
      className={`min-w-0 overflow-hidden rounded-xl bg-[#0f1623] border border-slate-800/90 shadow-sm ${className}`}
    >
      {children}
    </section>
  );
}

interface CardHeaderProps {
  title: string;
  subtitle?: string;
  icon?: ReactNode;
  right?: ReactNode;
  className?: string;
}

export function CardHeader({title, subtitle, icon, right, className = ''}: CardHeaderProps) {
  return (
    <div
      className={`px-5 py-4 border-b border-slate-800/80 flex flex-wrap items-center justify-between gap-3 ${className}`}
    >
      <div className="min-w-0 flex items-center gap-2.5">
        {icon && <span className="text-sky-400 shrink-0">{icon}</span>}
        <div className="min-w-0">
          <h2 className="text-sm font-semibold tracking-tight text-slate-100 truncate">
            {title}
          </h2>
          {subtitle && (
            <p className="text-xs text-slate-400 font-mono truncate mt-0.5">{subtitle}</p>
          )}
        </div>
      </div>
      {right && <div className="flex items-center gap-2 shrink-0">{right}</div>}
    </div>
  );
}
