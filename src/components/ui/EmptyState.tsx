import {AlertCircle, Inbox} from 'lucide-react';
import type {ReactNode} from 'react';

export function LoadingCardSkeleton({height = 'h-32'}: {height?: string}) {
  return (
    <div
      className={`${height} rounded-sm bg-noc-surface border border-white/15 animate-pulse p-5`}
    >
      <div className="h-3 w-24 bg-white/15 rounded-sm" />
      <div className="h-7 w-16 bg-white/10 rounded-sm mt-4" />
      <div className="h-2 w-full bg-white/10 rounded-sm mt-6" />
    </div>
  );
}

interface EmptyStateProps {
  title: string;
  description: string;
  icon?: ReactNode;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({title, description, icon, action, className = ''}: EmptyStateProps) {
  return (
    <div className={`py-8 px-5 text-center flex flex-col items-center justify-center rounded-sm border border-dashed border-white/20 bg-noc-elevated/40 ${className}`}>
      <div className="w-10 h-10 rounded-sm bg-white/5 border border-white/15 flex items-center justify-center text-noc-muted mb-3">
        {icon ?? <Inbox className="w-5 h-5" />}
      </div>
      <p className="text-sm font-bold text-white">{title}</p>
      <p className="text-xs text-noc-muted mt-1 max-w-md">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ApiErrorBanner({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="px-4 py-3 rounded-sm border border-rose-500/50 bg-rose-950/40 flex flex-wrap items-center justify-between gap-3 text-xs text-rose-100"
    >
      <div className="flex items-center gap-2.5">
        <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="min-h-10 px-3 py-2 rounded-sm border border-rose-500/60 bg-transparent hover:bg-rose-950 text-rose-100 font-bold transition-colors"
        >
          Retry
        </button>
      )}
    </div>
  );
}
