import { useState } from "react";
import { Play, Square, Loader2, Terminal, Zap } from "lucide-react";
import {
  startScraper,
  stopScraper,
  type ScraperJob,
  type ScraperStatus,
  type StoreOption,
  type ModeOption,
} from "../../lib/scraperApi";
import { STORE_LABELS, labelCategoria, num } from "../../lib/format";
import { InventoryPlan, ScannerCoverage } from "./InventoryPlan";

const STORES: StoreOption[] = ["pichau", "terabyte", "kabum"];

const MODES: { value: ModeOption; label: string; hint: string }[] = [
  {
    value: "incremental",
    label: "Incremental",
    hint: "Abre a página do produto só se ele é novo ou mudou de preço. Uso diário.",
  },
  {
    value: "complete",
    label: "Completo",
    hint: "Abre a página de todos os produtos. Mais lento, para revisão semanal.",
  },
  {
    value: "simple",
    label: "Simples",
    hint: "Só a vitrine: nome, preço e imagem, sem especificações.",
  },
  {
    value: "inventory",
    label: "Inventário",
    hint: "Não coleta nada: conta quantos produtos e páginas cada categoria tem. Gera o plano em ~1 min por loja.",
  },
  {
    value: "scanner",
    label: "Scanner",
    hint: "Percorre a listagem inteira e mede quantos dados cada loja entrega por item, com amostra de páginas de produto.",
  },
];

interface ScraperPanelProps {
  status: ScraperStatus | null;
  apiOffline: boolean;
  onChanged: () => void;
}

function JobProgress({
  job,
  onStop,
  busy,
}: {
  job: ScraperJob;
  onStop: (jobId: string) => void;
  busy: boolean;
}) {
  const percent = Math.min(100, Math.max(0, job.percent));
  const detalhe = [
    job.category ? labelCategoria(job.category) : null,
    job.page != null ? `página ${job.page}` : null,
    job.scroll_pass != null ? `scroll ${job.scroll_pass}` : null,
    job.collected != null ? `${num(job.collected)} coletados` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <div className="rounded-lg border border-gray-200 dark:border-gray-800 p-4">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-gray-900 dark:text-gray-100">
            {STORE_LABELS[job.store] || job.store}
            <span className="ml-2 font-normal text-gray-500 dark:text-gray-400">
              {job.mode}
            </span>
            {job.categories && (
              <span
                className="ml-2 rounded bg-gray-100 dark:bg-gray-800 px-1.5 py-0.5 text-xs font-normal text-gray-600 dark:text-gray-400"
                title={job.categories.join(", ")}
              >
                {job.categories.length} categorias
              </span>
            )}
          </p>
          <p className="mt-0.5 truncate text-xs text-gray-500 dark:text-gray-400">
            {job.running ? detalhe || "iniciando…" : job.message}
          </p>
        </div>
        <div className="flex shrink-0 items-center gap-3">
          <span className="text-lg font-bold text-accent-600 dark:text-accent-400 tabular-nums">
            {percent.toFixed(0)}%
          </span>
          {job.running && (
            <button
              onClick={() => onStop(job.id)}
              disabled={busy}
              title="Parar este processo"
              className="rounded-md border border-rose-300 dark:border-rose-900 p-1.5 text-rose-600 dark:text-rose-400 hover:bg-rose-50 dark:hover:bg-rose-900/20 disabled:opacity-50"
            >
              <Square className="h-3.5 w-3.5" />
            </button>
          )}
        </div>
      </div>
      <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-gray-700">
        <div
          className={`h-2.5 rounded-full transition-all duration-700 ${
            job.running
              ? "bg-gradient-to-r from-accent-600 to-accent-400"
              : job.exit_code === 0
                ? "bg-emerald-500"
                : "bg-rose-500"
          }`}
          style={{ width: `${Math.max(percent, job.running ? 2 : 0)}%` }}
        />
      </div>
    </div>
  );
}

export function ScraperPanel({ status, apiOffline, onChanged }: ScraperPanelProps) {
  const [stores, setStores] = useState<StoreOption[]>(["pichau", "terabyte"]);
  const [mode, setMode] = useState<ModeOption>("incremental");
  const [fresh, setFresh] = useState(false);
  const [duasCategorias, setDuasCategorias] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const running = status?.running ?? false;
  const percent = Math.min(100, Math.max(0, status?.percent ?? 0));
  const jobs = status?.jobs ?? [];
  const inventory = status?.inventory ?? {};
  const modeInfo = MODES.find((m) => m.value === mode);

  function toggleStore(store: StoreOption) {
    setStores((prev) =>
      prev.includes(store) ? prev.filter((s) => s !== store) : [...prev, store]
    );
  }

  async function handleStart() {
    setBusy(true);
    setActionError(null);
    try {
      await startScraper({
        stores,
        mode,
        fresh,
        workersPerStore: duasCategorias ? 2 : 1,
      });
      onChanged();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleStop(jobId?: string) {
    setBusy(true);
    setActionError(null);
    try {
      await stopScraper(jobId);
      onChanged();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  const processos = stores.length * (duasCategorias ? 2 : 1);

  return (
    <div className="space-y-6 max-w-4xl">
      {apiOffline && (
        <div className="rounded-lg border border-amber-300 dark:border-amber-900 bg-amber-50 dark:bg-amber-900/20 px-4 py-3 text-sm text-amber-700 dark:text-amber-300">
          API local não encontrada. Rode <code className="font-mono">local-viewer\iniciar.ps1</code>{" "}
          (sobe o <code className="font-mono">server.py</code> na porta 8088).
        </div>
      )}

      <div className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6 shadow-sm">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-4">
          Execução
        </h3>

        <span className="mb-2 block text-sm text-gray-600 dark:text-gray-400">
          Lojas (rodam em paralelo, um processo por loja)
        </span>
        <div className="flex flex-wrap gap-2">
          {STORES.map((s) => {
            const on = stores.includes(s);
            return (
              <button
                key={s}
                onClick={() => toggleStore(s)}
                disabled={running}
                className={`rounded-lg border px-4 py-2 text-sm font-medium transition-colors disabled:opacity-50 ${
                  on
                    ? "border-accent-500 bg-accent-50 dark:bg-accent-900/40 text-accent-700 dark:text-accent-300"
                    : "border-gray-200 dark:border-gray-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-800"
                }`}
              >
                {STORE_LABELS[s]}
              </button>
            );
          })}
        </div>

        <label className="mt-5 block">
          <span className="mb-1 block text-sm text-gray-600 dark:text-gray-400">
            Modo
          </span>
          <select
            value={mode}
            disabled={running}
            onChange={(e) => setMode(e.target.value as ModeOption)}
            className="w-full rounded-lg border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-950 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 disabled:opacity-50"
          >
            {MODES.map((m) => (
              <option key={m.value} value={m.value}>
                {m.label}
              </option>
            ))}
          </select>
        </label>
        {modeInfo && (
          <p className="mt-1.5 text-xs text-gray-500 dark:text-gray-400">
            {modeInfo.hint}
          </p>
        )}

        <div className="mt-4 space-y-2">
          <label className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
            <input
              type="checkbox"
              checked={fresh}
              disabled={running}
              onChange={(e) => setFresh(e.target.checked)}
              className="h-4 w-4 rounded accent-teal-500"
            />
            Começar do zero (ignora checkpoint)
          </label>
          <label className="flex items-start gap-2 text-sm text-gray-600 dark:text-gray-400">
            <input
              type="checkbox"
              checked={duasCategorias}
              disabled={running}
              onChange={(e) => setDuasCategorias(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded accent-teal-500"
            />
            <span>
              <span className="inline-flex items-center gap-1 font-medium text-gray-700 dark:text-gray-300">
                <Zap className="h-3.5 w-3.5" /> 2 processos por loja
                (experimental)
              </span>
              <br />
              Divide as categorias em dois navegadores com perfis separados. Dobra
              a velocidade, mas também o consumo de memória e o risco de bloqueio.
            </span>
          </label>
        </div>

        <div className="mt-6 flex flex-wrap items-center gap-3">
          {!running ? (
            <button
              onClick={handleStart}
              disabled={busy || apiOffline || stores.length === 0}
              className="flex items-center gap-2 rounded-lg bg-accent-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-accent-500 transition-colors disabled:opacity-50"
            >
              {busy ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Play className="h-4 w-4" />
              )}
              Iniciar {processos > 1 ? `${processos} processos` : "scraper"}
            </button>
          ) : (
            <button
              onClick={() => handleStop()}
              disabled={busy}
              className="flex items-center gap-2 rounded-lg bg-rose-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-rose-500 transition-colors disabled:opacity-50"
            >
              {busy ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Square className="h-4 w-4" />
              )}
              Parar tudo
            </button>
          )}
          {running && (
            <span className="flex items-center gap-2 text-sm text-accent-600 dark:text-accent-400">
              <span className="relative flex h-2.5 w-2.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-accent-400 opacity-75" />
                <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-accent-500" />
              </span>
              {jobs.filter((j) => j.running).length} processo(s) rodando
            </span>
          )}
        </div>

        {stores.length === 0 && (
          <p className="mt-3 text-sm text-amber-600 dark:text-amber-400">
            Selecione ao menos uma loja.
          </p>
        )}
        {actionError && (
          <p className="mt-3 text-sm text-rose-600 dark:text-rose-400">
            {actionError}
          </p>
        )}
      </div>

      <div className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Progresso
          </h3>
          <span className="text-2xl font-bold text-accent-600 dark:text-accent-400 tabular-nums">
            {percent.toFixed(0)}%
          </span>
        </div>
        <div className="w-full bg-gray-200 dark:bg-gray-700 rounded-full h-4 overflow-hidden">
          <div
            className={`h-4 rounded-full transition-all duration-700 ${
              running
                ? "bg-gradient-to-r from-accent-600 to-accent-400"
                : percent >= 100
                  ? "bg-emerald-500"
                  : "bg-accent-600"
            }`}
            style={{ width: `${Math.max(percent, running ? 2 : 0)}%` }}
          />
        </div>
        <p className="mt-3 text-sm text-gray-600 dark:text-gray-400">
          {status?.message || "Parado"}
        </p>

        {jobs.length > 0 && (
          <div className="mt-4 space-y-3">
            {jobs.map((job) => (
              <JobProgress
                key={job.id}
                job={job}
                busy={busy}
                onStop={handleStop}
              />
            ))}
          </div>
        )}

        <p className="mt-3 text-xs text-gray-400 dark:text-gray-500">
          {Object.keys(inventory).length > 0
            ? "Percentual ponderado pelo inventário: categorias grandes pesam mais."
            : "Sem inventário, cada categoria pesa igual. Rode o modo Inventário para o percentual real."}
        </p>
      </div>

      <InventoryPlan inventory={inventory} />
      <ScannerCoverage inventory={inventory} />

      {jobs.some((j) => j.logs_tail.length > 0) && (
        <div className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6 shadow-sm">
          <h3 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-gray-100 mb-3">
            <Terminal className="h-4 w-4" /> Log
          </h3>
          <div className="space-y-4">
            {jobs
              .filter((j) => j.logs_tail.length > 0)
              .map((job) => (
                <div key={job.id}>
                  <p className="mb-1 text-xs font-semibold text-gray-500 dark:text-gray-400">
                    {STORE_LABELS[job.store] || job.store}
                    {job.categories && ` (${job.categories.length} categorias)`}
                  </p>
                  <pre className="max-h-60 overflow-auto rounded-lg bg-gray-50 dark:bg-gray-950 p-4 text-xs leading-relaxed text-gray-700 dark:text-gray-300 whitespace-pre-wrap">
                    {job.logs_tail.join("\n")}
                  </pre>
                </div>
              ))}
          </div>
        </div>
      )}
    </div>
  );
}
