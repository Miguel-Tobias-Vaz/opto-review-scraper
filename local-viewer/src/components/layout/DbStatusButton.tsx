import { useCallback, useEffect, useState } from "react";

interface DbStatus {
  connected: boolean;
  total: number | null;
  message: string;
}

type Phase = "checking" | "connected" | "offline";

export function DbStatusButton() {
  const [phase, setPhase] = useState<Phase>("checking");
  const [status, setStatus] = useState<DbStatus | null>(null);

  const check = useCallback(async () => {
    setPhase("checking");
    try {
      const res = await fetch("/api/db/status");
      const body = (await res.json()) as Partial<DbStatus> & { message?: string };
      const connected = Boolean(body.connected);
      setStatus({
        connected,
        total: typeof body.total === "number" ? body.total : null,
        message: body.message || (connected ? "Conectado ao Supabase." : "Banco offline."),
      });
      setPhase(connected ? "connected" : "offline");
    } catch {
      setStatus({
        connected: false,
        total: null,
        message: "API local offline. O server.py na porta 8088 não respondeu.",
      });
      setPhase("offline");
    }
  }, []);

  useEffect(() => {
    check();
    const timer = setInterval(check, 30_000);
    return () => clearInterval(timer);
  }, [check]);

  const label =
    phase === "checking"
      ? "Verificando banco"
      : phase === "connected"
        ? "Banco conectado"
        : "Banco offline";

  const tone =
    phase === "connected"
      ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-300 hover:border-emerald-400"
      : phase === "offline"
        ? "border-red-500/50 bg-red-500/10 text-red-300 hover:border-red-400"
        : "border-neutral-700 bg-neutral-950 text-gray-400";

  const dot =
    phase === "connected"
      ? "bg-emerald-400"
      : phase === "offline"
        ? "bg-red-400"
        : "bg-gray-500";

  return (
    <button
      type="button"
      onClick={check}
      title={status?.message || "Testar conexão com o Supabase"}
      className={`inline-flex items-center gap-2 rounded-full border px-3.5 py-2 text-sm font-medium transition-colors ${tone}`}
    >
      <span className="relative flex h-2.5 w-2.5">
        {phase === "connected" && (
          <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-70" />
        )}
        <span className={`relative inline-flex h-2.5 w-2.5 rounded-full ${dot}`} />
      </span>
      {label}
    </button>
  );
}
