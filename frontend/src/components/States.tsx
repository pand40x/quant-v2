import { Loader2, AlertTriangle, RefreshCw, Inbox } from "lucide-react";

export function Spinner({ label = "Yükleniyor…" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-3 py-24 text-slate-500 dark:text-slate-400">
      <Loader2 className="h-5 w-5 animate-spin" />
      <span className="text-sm">{label}</span>
    </div>
  );
}

export function ErrorState({
  error,
  label = "Veri yüklenemedi",
  onRetry,
}: {
  error?: unknown;
  label?: string;
  /** When provided, renders a "Tekrar dene" button (e.g. react-query refetch). */
  onRetry?: () => void;
}) {
  const msg =
    error instanceof Error ? error.message : error ? String(error) : "";
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-24 text-center">
      <AlertTriangle className="h-6 w-6 text-rose-600 dark:text-rose-400" />
      <div>
        <p className="text-sm font-medium text-rose-600 dark:text-rose-400">{label}</p>
        {msg ? <p className="mt-0.5 text-xs text-rose-400 dark:text-rose-400/80">{msg}</p> : null}
      </div>
      {onRetry ? (
        <button
          type="button"
          onClick={onRetry}
          className="inline-flex items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:bg-slate-800"
        >
          <RefreshCw className="h-4 w-4" />
          Tekrar dene
        </button>
      ) : null}
    </div>
  );
}

export function EmptyState({ label = "Kayıt yok" }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-16 text-center text-slate-400 dark:text-slate-500">
      <Inbox className="h-6 w-6" />
      <p className="text-sm">{label}</p>
    </div>
  );
}
