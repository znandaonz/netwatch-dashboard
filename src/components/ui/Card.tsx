import type {ReactNode} from 'react';

interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({children, className = ''}: CardProps) {
  return (
    <section
      className={`noc-card min-w-0 ${className}`}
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
      className={`noc-card-header px-5 py-4 pl-6 flex flex-wrap items-center justify-between gap-3 ${className}`}
    >
      <div className="min-w-0 flex items-center gap-2.5">
        {icon && <span className="text-nvidia shrink-0">{icon}</span>}
        <div className="min-w-0">
          <h2 className="text-base font-bold tracking-tight text-white truncate">
            {title}
          </h2>
          {subtitle && (
            <p className="text-xs text-noc-muted truncate mt-0.5">{subtitle}</p>
          )}
        </div>
      </div>
      {right && <div className="flex items-center gap-2 shrink-0">{right}</div>}
    </div>
  );
}
