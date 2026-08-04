import { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  CircleAlert,
  Clock3,
  Loader2,
  RefreshCw,
  ScrollText,
  XCircle,
} from "lucide-react";
import {
  getAnalystReports,
  getQuarantine,
  getRunLog,
  getRuns,
  type AnalystReport,
  type QuarantineStore,
  type ScraperRun,
  type ScraperRunsResponse,
} from "../../lib/scraperApi";
import { fmtDate } from "../../lib/format";

function formatDuration(sec: number | null | undefined): string {
  if (sec == null || Number.isNaN(sec)) return "—";
  const s = Math.max(0, Math.floor(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${h}h ${m}m`;
  if (m > 0) return `${m}m ${r}s`;
  return `${r}s`;
}

function StatusBadge({ status }: { status: string }) {
  const map: Record<
    string,
    { label: string; className: string; icon: typeof CheckCircle2 }
  > = {
    ok: {
      label: "OK",
      className:
        "bg-emerald-50 text-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300",
      icon: CheckCircle2,
    },
    error: {
      label: "Erro",
      className: "bg-red-50 text-red-800 dark:bg-red-950/40 dark:text-red-300",
      icon: XCircle,
    },
    stopped: {
      label: "Parado",
      className:
        "bg-amber-50 text-amber-900 dark:bg-amber-950/40 dark:text-amber-300",
      icon: CircleAlert,
    },
    running: {
      label: "Rodando",
      className:
        "bg-sky-50 text-sky-900 dark:bg-sky-950/40 dark:text-sky-300",
      icon: Loader2,
    },
    unknown: {
      label: "?",
      className:
        "bg-neutral-100 text-neutral-700 dark:bg-neutral-900 dark:text-neutral-300",
      icon: Clock3,
    },
  };
  const cfg = map[status] || map.unknown;
  const Icon = cfg.icon;
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium ${cfg.className}`}
    >
      <Icon className={`h-3.5 w-3.5 ${status === "running" ? "animate-spin" : ""}`} />
      {cfg.label}
    </span>
  );
}

function StatCard({
  label,
  value,
  hint,
}: {
  label: string;
  value: string | number;
  hint?: string;
}) {
  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-4 py-3">
      <p className="text-xs uppercase tracking-wide text-gray-500 dark:text-neutral-400">
        {label}
      </p>
      <p className="mt-1 text-2xl font-semibold tabular-nums text-gray-900 dark:text-gray-100">
        {value}
      </p>
      {hint && (
        <p className="mt-1 text-xs text-gray-500 dark:text-neutral-500">{hint}</p>
      )}
    </div>
  );
}

export function LogsPage() {
  const [data, setData] = useState<ScraperRunsResponse | null>(null);
  const [analyst, setAnalyst] = useState<Record<string, AnalystReport>>({});
  const [quarantine, setQuarantine] = useState<Record<string, QuarantineStore>>(
    {}
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [storeFilter, setStoreFilter] = useState<string>("all");
  const [selected, setSelected] = useState<ScraperRun | null>(null);
  const [logText, setLogText] = useState<string>("");
  const [logLoading, setLogLoading] = useState(false);
  const [logError, setLogError] = useState<string | null>(null);
  const [truncated, setTruncated] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, reports, q] = await Promise.all([
        getRuns(),
        getAnalystReports().catch(() => ({ ok: false, reports: {} })),
        getQuarantine().catch(() => ({ ok: false, quarantine: {} })),
      ]);
      setData(res);
      setAnalyst(reports.reports || {});
      setQuarantine(q.quarantine || {});
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, [load]);

  async function openLog(run: ScraperRun) {
    setSelected(run);
    setLogText("");
    setLogError(null);
    setTruncated(false);
    setLogLoading(true);
    try {
      const res = await getRunLog(run.run_id);
      setLogText(res.log || "");
      setTruncated(Boolean(res.truncated));
    } catch (e) {
      setLogError(e instanceof Error ? e.message : String(e));
    } finally {
      setLogLoading(false);
    }
  }

  const runs = (data?.runs || []).filter(
    (r) => storeFilter === "all" || r.store === storeFilter
  );

  const analystEntries = Object.entries(analyst).filter(
    ([store]) => storeFilter === "all" || store === storeFilter
  );

  const quarantineEntries = Object.entries(quarantine).filter(
    ([store, q]) =>
      (storeFilter === "all" || store === storeFilter) && (q?.total || 0) > 0
  );

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-gray-600 dark:text-gray-400">
          Histórico de execuções do scraper (persistente entre reinícios da API).
        </p>
        <button
          onClick={load}
          disabled={loading}
          className="inline-flex items-center gap-2 rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-3 py-2 text-sm text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-900 disabled:opacity-50"
        >
          <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          Atualizar
        </button>
      </div>

      {error && (
        <div className="rounded-lg border border-red-300 dark:border-red-900 bg-red-50 dark:bg-red-950/30 px-4 py-3 text-sm text-red-800 dark:text-red-200">
          {error}
        </div>
      )}

      {analystEntries.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-medium text-gray-800 dark:text-gray-200">
            Último analista
          </h2>
          <div className="grid gap-3 md:grid-cols-3">
            {analystEntries.map(([store, report]) => {
              const r = report.resumo || {
                new: 0,
                changed: 0,
                unchanged: 0,
                missing: 0,
                broken_categories: [],
              };
              const missingHoje =
                report.missing_hoje ?? r.missing ?? 0;
              return (
                <div
                  key={store}
                  className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-4 py-3"
                >
                  <div className="flex items-baseline justify-between gap-2">
                    <p className="capitalize font-medium text-gray-900 dark:text-gray-100">
                      {store}
                    </p>
                    <p className="text-xs text-gray-500 dark:text-neutral-500">
                      {fmtDate(report.rodado_em)}
                    </p>
                  </div>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-sm">
                    <p>
                      <span className="text-gray-500 dark:text-neutral-400">
                        Novos{" "}
                      </span>
                      <span className="font-semibold tabular-nums">{r.new}</span>
                    </p>
                    <p>
                      <span className="text-gray-500 dark:text-neutral-400">
                        Alterados{" "}
                      </span>
                      <span className="font-semibold tabular-nums">
                        {r.changed}
                      </span>
                    </p>
                    <p>
                      <span className="text-gray-500 dark:text-neutral-400">
                        Iguais{" "}
                      </span>
                      <span className="font-semibold tabular-nums">
                        {r.unchanged}
                      </span>
                    </p>
                    <p>
                      <span className="text-amber-700 dark:text-amber-400">
                        Missing hoje{" "}
                      </span>
                      <span className="font-semibold tabular-nums text-amber-800 dark:text-amber-300">
                        {missingHoje}
                      </span>
                    </p>
                  </div>
                  <p className="mt-2 text-xs text-gray-500 dark:text-neutral-500">
                    {(r.cards_vistos ?? 0).toLocaleString("pt-BR")} cards ·{" "}
                    {(r.broken_categories || []).length} categoria(s) quebrada(s)
                    {report.duracao_seg != null
                      ? ` · ${formatDuration(report.duracao_seg)}`
                      : ""}
                  </p>
                  {missingHoje > 0 && (report.missing_amostra || []).length > 0 && (
                    <ul className="mt-2 max-h-24 overflow-auto text-[11px] text-gray-500 dark:text-neutral-500 space-y-0.5">
                      {(report.missing_amostra || []).slice(0, 5).map((m) => (
                        <li key={m.link} className="truncate">
                          [{m.categoria || "?"}] {m.link}
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {quarantineEntries.length > 0 && (
        <div className="space-y-3">
          <h2 className="text-sm font-medium text-gray-800 dark:text-gray-200">
            Quarentena de specs
          </h2>
          <div className="grid gap-3 md:grid-cols-3">
            {quarantineEntries.map(([store, q]) => (
              <div
                key={store}
                className="rounded-xl border border-amber-200 dark:border-amber-900/50 bg-amber-50/50 dark:bg-amber-950/20 px-4 py-3"
              >
                <div className="flex items-baseline justify-between gap-2">
                  <p className="capitalize font-medium text-gray-900 dark:text-gray-100">
                    {store}
                  </p>
                  <p className="text-xs text-gray-500 dark:text-neutral-500">
                    {q.atualizado_em ? fmtDate(q.atualizado_em) : "—"}
                  </p>
                </div>
                <p className="mt-2 text-2xl font-semibold tabular-nums text-amber-900 dark:text-amber-200">
                  {q.total}
                </p>
                <p className="text-xs text-gray-500 dark:text-neutral-500">
                  produtos com ficha incompleta (fila heal)
                </p>
                {(q.amostra || []).length > 0 && (
                  <ul className="mt-2 max-h-24 overflow-auto text-[11px] text-gray-600 dark:text-neutral-400 space-y-0.5">
                    {q.amostra.slice(0, 5).map((m) => (
                      <li key={m.link} className="truncate">
                        [{m.categoria || "?"}] {m.link}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            ))}
          </div>
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatCard label="Total de runs" value={data?.total ?? "—"} />
        <StatCard
          label="Pichau"
          value={data?.by_store?.pichau ?? 0}
          hint="execuções"
        />
        <StatCard
          label="Terabyte"
          value={data?.by_store?.terabyte ?? 0}
          hint="execuções"
        />
        <StatCard
          label="Kabum"
          value={data?.by_store?.kabum ?? 0}
          hint="execuções"
        />
      </div>

      <div className="flex flex-wrap gap-2">
        {(["all", "pichau", "terabyte", "kabum"] as const).map((s) => (
          <button
            key={s}
            onClick={() => setStoreFilter(s)}
            className={`rounded-full px-3 py-1 text-xs font-medium border transition-colors ${
              storeFilter === s
                ? "border-neutral-900 dark:border-white bg-neutral-900 text-white dark:bg-white dark:text-black"
                : "border-gray-200 dark:border-neutral-800 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-neutral-900"
            }`}
          >
            {s === "all" ? "Todas" : s}
          </button>
        ))}
      </div>

      <div className="overflow-hidden rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950">
        <div className="overflow-x-auto">
          <table className="min-w-full text-sm">
            <thead className="bg-gray-50 dark:bg-neutral-900/60 text-left text-xs uppercase tracking-wide text-gray-500 dark:text-neutral-400">
              <tr>
                <th className="px-4 py-3 font-medium">Quando</th>
                <th className="px-4 py-3 font-medium">Loja</th>
                <th className="px-4 py-3 font-medium">Modo</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Coletados</th>
                <th className="px-4 py-3 font-medium">Duração</th>
                <th className="px-4 py-3 font-medium" />
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100 dark:divide-neutral-900">
              {loading && !data && (
                <tr>
                  <td
                    colSpan={7}
                    className="px-4 py-8 text-center text-gray-500 dark:text-neutral-400"
                  >
                    Carregando histórico…
                  </td>
                </tr>
              )}
              {!loading && runs.length === 0 && (
                <tr>
                  <td
                    colSpan={7}
                    className="px-4 py-8 text-center text-gray-500 dark:text-neutral-400"
                  >
                    Nenhuma execução registrada ainda. Rode o scraper pela página
                    Scraper.
                  </td>
                </tr>
              )}
              {runs.map((run) => (
                <tr
                  key={run.run_id}
                  className="hover:bg-gray-50/80 dark:hover:bg-neutral-900/40"
                >
                  <td className="px-4 py-3 whitespace-nowrap text-gray-800 dark:text-gray-200">
                    <div>{fmtDate(run.started_at || run.finished_at)}</div>
                    <div className="text-xs text-gray-500 dark:text-neutral-500">
                      {run.message}
                    </div>
                  </td>
                  <td className="px-4 py-3 capitalize font-medium">{run.store}</td>
                  <td className="px-4 py-3 text-gray-600 dark:text-gray-300">
                    {run.mode || "—"}
                    {run.resume ? (
                      <span className="ml-1 text-xs text-amber-600 dark:text-amber-400">
                        resume
                      </span>
                    ) : null}
                  </td>
                  <td className="px-4 py-3">
                    <StatusBadge status={run.status} />
                  </td>
                  <td className="px-4 py-3 tabular-nums">
                    {run.collected != null ? (
                      <span>
                        {run.collected.toLocaleString("pt-BR")}
                        {run.sold_out != null && (
                          <span className="text-xs text-gray-500 dark:text-neutral-500 ml-1">
                            ({run.sold_out} esgot.)
                          </span>
                        )}
                      </span>
                    ) : (
                      "—"
                    )}
                  </td>
                  <td className="px-4 py-3 tabular-nums text-gray-600 dark:text-gray-300">
                    {formatDuration(run.duration_sec)}
                  </td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => openLog(run)}
                      className="inline-flex items-center gap-1.5 rounded-md border border-gray-200 dark:border-neutral-800 px-2.5 py-1.5 text-xs font-medium text-gray-700 dark:text-gray-200 hover:bg-gray-50 dark:hover:bg-neutral-900"
                    >
                      <ScrollText className="h-3.5 w-3.5" />
                      Log
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {selected && (
        <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 overflow-hidden">
          <div className="flex items-center justify-between gap-3 border-b border-gray-200 dark:border-neutral-800 px-4 py-3">
            <div className="min-w-0">
              <p className="font-medium text-gray-900 dark:text-gray-100 truncate">
                Log — {selected.store} ({selected.run_id})
              </p>
              <p className="text-xs text-gray-500 dark:text-neutral-400">
                {fmtDate(selected.started_at)} ·{" "}
                {selected.collected != null
                  ? `${selected.collected} coletados`
                  : "sem resumo"}
                {truncated ? " · truncado" : ""}
              </p>
            </div>
            <button
              onClick={() => setSelected(null)}
              className="text-sm text-gray-500 hover:text-gray-900 dark:hover:text-white"
            >
              Fechar
            </button>
          </div>
          <div className="max-h-[28rem] overflow-auto bg-neutral-950 text-neutral-200">
            {logLoading && (
              <p className="px-4 py-6 text-sm text-neutral-400">Carregando log…</p>
            )}
            {logError && (
              <p className="px-4 py-6 text-sm text-red-300">{logError}</p>
            )}
            {!logLoading && !logError && (
              <pre className="px-4 py-3 text-[11px] leading-5 whitespace-pre-wrap font-mono">
                {logText || "(log vazio)"}
              </pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
