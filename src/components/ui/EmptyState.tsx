import {AlertCircle, Inbox} from 'lucide-react';
import type {ReactNode} from 'react';

export function LoadingCardSkeleton({height = 'h-32'}: {height?: string}) {
  return (
    <div
      className={`${height} rounded-xl bg-[#0f1623] border border-slate-800/80 animate-pulse p-5`}
    >
      <div className="h-3 w-24 bg-slate-800 rounded" />
      <div className="h-7 w-16 bg-slate-800/80 rounded mt-4" />
      <div className="h-2 w-full bg-slate-800/50 rounded mt-6" />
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
    <div className={`py-8 px-5 text-center flex flex-col items-center justify-center rounded-xl border border-dashed border-slate-800 bg-[#0b101b]/50 ${className}`}>
      <div className="w-10 h-10 rounded-full bg-slate-800/70 border border-slate-700/70 flex items-center justify-center text-slate-400 mb-3">
        {icon ?? <Inbox className="w-5 h-5" />}
      </div>
      <p className="text-sm font-medium text-slate-200">{title}</p>
      <p className="text-xs text-slate-400 mt-1 max-w-md">{description}</p>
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
      className="px-4 py-3 rounded-xl border border-rose-500/35 bg-rose-500/10 flex flex-wrap items-center justify-between gap-3 text-xs text-rose-200"
    >
      <div className="flex items-center gap-2.5">
        <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
        <span className="font-mono">{message}</span>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="px-2.5 py-1 rounded-md bg-rose-500/20 hover:bg-rose-500/30 text-rose-100 font-medium transition-colors"
        >
          Retry
        </button>
      )}
    </div>
  );
}
