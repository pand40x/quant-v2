import { Loader2, AlertTriangle } from "lucide-react";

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
}: {
  error?: unknown;
  label?: string;
}) {
  const msg =
    error instanceof Error ? error.message : error ? String(error) : "";
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-24 text-center text-rose-600">
      <AlertTriangle className="h-6 w-6" />
      <p className="text-sm font-medium">{label}</p>
      {msg ? <p className="text-xs text-rose-400">{msg}</p> : null}
    </div>
  );
}
