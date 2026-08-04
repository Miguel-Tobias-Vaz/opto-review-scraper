import { useEffect, useState } from "react";
import { Play, Square, Loader2, Terminal, Zap, RotateCcw, Clock } from "lucide-react";
import {
  startScraper,
  stopScraper,
  type ScraperJob,
  type ScraperStatus,
  type StoreOption,
  type ModeOption,
} from "../../lib/scraperApi";
import {
  STORE_LABELS,
  duracaoEntre,
  labelCategoria,
  num,
} from "../../lib/format";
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
  {
    value: "analyst",
    label: "Analista",
    hint: "Compara a vitrine com o banco (listing_hash). Não abre PDP nem grava produtos — só reporta novos, alterados e sumidos.",
  },
];

interface ScraperPanelProps {
  status: ScraperStatus | null;
  apiOffline: boolean;
  onChanged: () => void;
}

/** Re-renderiza a cada segundo para o cronômetro andar entre os polls do status. */
function useCronometro(ativo: boolean) {
  const [, setTick] = useState(0);
  useEffect(() => {
    if (!ativo) return;
    const id = window.setInterval(() => setTick((t) => t + 1), 1000);
    return () => window.clearInterval(id);
  }, [ativo]);
}

/** Início mais antigo e fim mais recente entre os jobs. */
function janelaDeExecucao(jobs: ScraperJob[]): {
  inicio: string | null;
  fim: string | null;
} {
  const inicios = jobs.map((j) => j.started_at).filter(Boolean) as string[];
  if (inicios.length === 0) return { inicio: null, fim: null };

  const inicio = inicios.reduce((a, b) => (a < b ? a : b));
  if (jobs.some((j) => j.running)) return { inicio, fim: null };

  const fins = jobs.map((j) => j.finished_at).filter(Boolean) as string[];
  return { inicio, fim: fins.length ? fins.reduce((a, b) => (a > b ? a : b)) : null };
}

function JobProgress({
  job,
  onStop,
  onResume,
  canResume,
  busy,
}: {
  job: ScraperJob;
  onStop: (jobId: string) => void;
  onResume: (job: ScraperJob) => void;
  canResume: boolean;
  busy: boolean;
}) {
  const percent = Math.min(100, Math.max(0, job.percent));
  const tempo = duracaoEntre(job.started_at, job.running ? null : job.finished_at);
  const detalhe = [
    job.category ? labelCategoria(job.category) : null,
    job.page != null ? `página ${job.page}` : null,
    job.scroll_pass != null ? `scroll ${job.scroll_pass}` : null,
    job.collected != null ? `${num(job.collected)} coletados` : null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <div className="rounded-lg border border-gray-200 dark:border-neutral-800 p-4">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-gray-900 dark:text-gray-100">
            {STORE_LABELS[job.store] || job.store}
            <span className="ml-2 font-normal text-gray-500 dark:text-gray-400">
              {job.mode}
            </span>
            {job.categories && (
              <span
                className="ml-2 rounded bg-gray-100 dark:bg-neutral-900 px-1.5 py-0.5 text-xs font-normal text-gray-600 dark:text-gray-400"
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
        <div className="flex shrink-0 items-center gap-2">
          {job.started_at && (
            <span
              className="flex items-center gap-1 text-xs tabular-nums text-gray-500 dark:text-gray-400"
              title={job.running ? "Tempo rodando" : "Duração da execução"}
            >
              <Clock className="h-3.5 w-3.5" />
              {tempo}
            </span>
          )}
          <span className="text-lg font-bold text-neutral-900 dark:text-white tabular-nums">
            {percent.toFixed(0)}%
          </span>
          {job.running ? (
            <button
              onClick={() => onStop(job.id)}
              disabled={busy}
              title="Parar este processo"
              className="rounded-md border border-neutral-400 dark:border-neutral-600 p-1.5 text-neutral-700 dark:text-neutral-300 hover:bg-neutral-100 dark:hover:bg-neutral-900 disabled:opacity-50"
            >
              <Square className="h-3.5 w-3.5" />
            </button>
          ) : (
            canResume && (
              <button
                onClick={() => onResume(job)}
                disabled={busy}
                title="Retomar deste checkpoint"
                className="rounded-md border border-neutral-400 dark:border-neutral-600 p-1.5 text-neutral-900 dark:text-white hover:bg-neutral-100 dark:hover:bg-neutral-900 disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" />
              </button>
            )
          )}
        </div>
      </div>
      <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-neutral-800">
        <div
          className={`h-2.5 rounded-full transition-all duration-700 ${
            job.running
              ? "bg-white"
              : job.exit_code === 0
                ? "bg-white"
                : "bg-neutral-500"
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
  const checkpoints = status?.checkpoints ?? [];
  const { inicio, fim } = janelaDeExecucao(jobs);
  const tempoTotal = duracaoEntre(inicio, fim);

  useCronometro(running);

  const modeInfo = MODES.find((m) => m.value === mode);
  const hasCheckpoint = checkpoints.length > 0;
  const canResumeSelected = checkpoints.some((ck) =>
    stores.includes(ck.store as StoreOption)
  );

  const dualWorkersAllowed = stores.includes("kabum");
  const effectiveDual = dualWorkersAllowed && duasCategorias;
  const processos =
    stores.filter((s) => s === "kabum").length * (effectiveDual ? 2 : 1) +
    stores.filter((s) => s !== "kabum").length;

  function toggleStore(store: StoreOption) {
    setStores((prev) =>
      prev.includes(store) ? prev.filter((s) => s !== store) : [...prev, store]
    );
  }

  function jobHasCheckpoint(job: ScraperJob): boolean {
    const suffix = job.id.includes("_") ? job.id.slice(job.store.length + 1) : "";
    return checkpoints.some(
      (ck) => ck.store === job.store && (ck.suffix || "") === (suffix || "")
    );
  }

  async function handleStart(opts?: { resume?: boolean; fresh?: boolean }) {
    setBusy(true);
    setActionError(null);
    try {
      const resume = Boolean(opts?.resume);
      await startScraper({
        stores,
        mode,
        fresh: resume ? false : Boolean(opts?.fresh ?? fresh),
        resume,
        workersPerStore: effectiveDual ? 2 : 1,
      });
      onChanged();
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleResumeJob(job: ScraperJob) {
    setBusy(true);
    setActionError(null);
    try {
      const suffix = job.id.includes("_") ? job.id.slice(job.store.length + 1) : "";
      await startScraper({
        stores: [job.store as StoreOption],
        mode: (job.mode as ModeOption) || mode,
        fresh: false,
        resume: true,
        workersPerStore: 1,
        categories: job.categories,
        suffix,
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

  return (
    <div className="space-y-6">
      {apiOffline && (
        <div className="rounded-lg border border-neutral-400 dark:border-neutral-700 bg-neutral-100 dark:bg-neutral-900 px-4 py-3 text-sm text-neutral-800 dark:text-neutral-200">
          API local não encontrada. Rode <code className="font-mono">local-viewer\iniciar.ps1</code>{" "}
          (sobe o <code className="font-mono">server.py</code> na porta 8088).
        </div>
      )}

      {status?.health?.blocks && status.health.blocks.length > 0 && (
        <div className="rounded-lg border border-neutral-500 dark:border-neutral-600 bg-neutral-100 dark:bg-neutral-900 px-4 py-3 text-sm text-neutral-800 dark:text-neutral-200">
          <p className="font-semibold">Possível bloqueio anti-bot</p>
          <ul className="mt-1 space-y-1 text-xs">
            {status.health.blocks.map((b) => (
              <li key={b.store}>
                <span className="font-medium">{STORE_LABELS[b.store] || b.store}</span>
                {b.samples[0] ? ` — ${b.samples[0]}` : ""}
              </li>
            ))}
          </ul>
          <p className="mt-2 text-xs opacity-80">
            Pichau/Terabyte: rode local com perfil quente ou configure{" "}
            <code className="font-mono">SCRAPER_PROXY_URL</code>.
          </p>
        </div>
      )}

      {status?.health?.lag && status.health.lag.length > 0 && (
        <div className="rounded-lg border border-neutral-400 dark:border-neutral-700 bg-neutral-100 dark:bg-neutral-900 px-4 py-3 text-sm text-neutral-800 dark:text-neutral-200">
          <p className="font-semibold">Supabase atrasado vs JSON local</p>
          <ul className="mt-1 space-y-1 text-xs">
            {status.health.lag.map((l) => (
              <li key={l.store}>
                {STORE_LABELS[l.store] || l.store}: JSON {num(l.local_json)} · Supabase{" "}
                {num(l.supabase)} (+{num(l.diff)})
              </li>
            ))}
          </ul>
        </div>
      )}

      {status?.health?.supabase_error && (
        <div className="rounded-lg border border-gray-300 dark:border-neutral-700 bg-gray-50 dark:bg-neutral-950 px-4 py-3 text-xs text-gray-600 dark:text-gray-400">
          Health Supabase: {status.health.supabase_error}
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-2 xl:items-start">
      <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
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
                    ? "border-white bg-neutral-100 dark:bg-neutral-900 text-neutral-900 dark:text-white"
                    : "border-gray-200 dark:border-neutral-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-neutral-900"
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
            className="w-full rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-black px-3 py-2 text-sm text-gray-900 dark:text-gray-100 disabled:opacity-50"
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
              className="h-4 w-4 rounded accent-neutral-100"
            />
            Começar do zero (ignora checkpoint)
          </label>
          <label className="flex items-start gap-2 text-sm text-gray-600 dark:text-gray-400">
            <input
              type="checkbox"
              checked={duasCategorias && dualWorkersAllowed}
              disabled={running || !dualWorkersAllowed}
              onChange={(e) => setDuasCategorias(e.target.checked)}
              className="mt-0.5 h-4 w-4 rounded accent-neutral-100 disabled:opacity-50"
            />
            <span>
              <span className="inline-flex items-center gap-1 font-medium text-gray-700 dark:text-gray-300">
                <Zap className="h-3.5 w-3.5" /> 2 processos (só Kabum)
              </span>
              <br />
              {dualWorkersAllowed
                ? "Divide as categorias da Kabum em dois navegadores. Pichau/Terabyte ficam sempre com 1 worker."
                : "Disponível apenas com Kabum selecionada. Pichau/Terabyte usam 1 worker (anti-bloqueio)."}
            </span>
          </label>
        </div>

        {hasCheckpoint && !running && (
          <div className="mt-4 rounded-lg border border-neutral-400 dark:border-neutral-700 bg-neutral-100 dark:bg-neutral-900 px-3 py-2 text-xs text-neutral-800 dark:text-neutral-200">
            Checkpoint salvo
            {checkpoints.map((ck) => (
              <span key={`${ck.store}-${ck.suffix}`} className="ml-1">
                · {STORE_LABELS[ck.store] || ck.store}
                {ck.category ? ` / ${labelCategoria(ck.category)}` : ""}
                {ck.page != null ? ` p.${ck.page}` : ""}
              </span>
            ))}
            . Use <strong>Retomar</strong> para continuar de onde parou.
          </div>
        )}

        <div className="mt-6 flex flex-wrap items-center gap-3">
          {running ? (
            <button
              onClick={() => handleStop()}
              disabled={busy}
              className="flex items-center gap-2 rounded-lg bg-white dark:bg-neutral-950 px-5 py-2.5 text-sm font-semibold text-black dark:text-white shadow-sm border border-neutral-400 dark:border-neutral-600 hover:bg-neutral-100 dark:hover:bg-neutral-900 transition-colors disabled:opacity-50"
            >
              {busy ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Square className="h-4 w-4" />
              )}
              Parar
            </button>
          ) : (
            <>
              {canResumeSelected && (
                <button
                  onClick={() => handleStart({ resume: true })}
                  disabled={busy || apiOffline || stores.length === 0}
                  className="flex items-center gap-2 rounded-lg bg-neutral-900 dark:bg-white px-5 py-2.5 text-sm font-semibold text-white dark:text-black shadow-sm hover:bg-neutral-700 dark:hover:bg-neutral-200 transition-colors disabled:opacity-50"
                >
                  {busy ? (
                    <Loader2 className="h-4 w-4 animate-spin" />
                  ) : (
                    <RotateCcw className="h-4 w-4" />
                  )}
                  Retomar
                </button>
              )}
              <button
                onClick={() => handleStart({ fresh: canResumeSelected ? true : fresh })}
                disabled={busy || apiOffline || stores.length === 0}
                className={`flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-semibold shadow-sm transition-colors disabled:opacity-50 ${
                  canResumeSelected
                    ? "border border-gray-300 dark:border-neutral-700 bg-white dark:bg-black text-gray-800 dark:text-gray-100 hover:bg-gray-50 dark:hover:bg-gray-900"
                    : "bg-neutral-900 text-white dark:bg-white dark:text-black hover:bg-neutral-700 dark:hover:bg-neutral-200"
                }`}
              >
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Play className="h-4 w-4" />
                )}
                {canResumeSelected
                  ? "Iniciar do zero"
                  : `Iniciar ${processos > 1 ? `${processos} processos` : "scraper"}`}
              </button>
            </>
          )}
          {running && (
            <span className="flex items-center gap-2 text-sm text-neutral-900 dark:text-white">
              <span className="relative flex h-2.5 w-2.5">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-white opacity-75" />
                <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-white" />
              </span>
              {jobs.filter((j) => j.running).length} processo(s) rodando
            </span>
          )}
        </div>

        {stores.length === 0 && (
          <p className="mt-3 text-sm text-neutral-600 dark:text-neutral-300">
            Selecione ao menos uma loja.
          </p>
        )}
        {actionError && (
          <p className="mt-3 text-sm text-neutral-700 dark:text-neutral-300">
            {actionError}
          </p>
        )}
      </div>

      <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
        <div className="flex items-center justify-between mb-3">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Progresso
          </h3>
          <div className="flex items-center gap-3">
            {inicio && (
              <span
                className="flex items-center gap-1.5 text-sm tabular-nums text-gray-600 dark:text-gray-400"
                title={running ? "Tempo rodando" : "Duração da última execução"}
              >
                <Clock className="h-4 w-4" />
                {tempoTotal}
              </span>
            )}
            <span className="text-2xl font-bold text-neutral-900 dark:text-white tabular-nums">
              {percent.toFixed(0)}%
            </span>
          </div>
        </div>
        <div className="w-full bg-gray-200 dark:bg-neutral-800 rounded-full h-4 overflow-hidden">
          <div
            className={`h-4 rounded-full transition-all duration-700 ${
              running
                ? "bg-white"
                : percent >= 100
                  ? "bg-white"
                  : "bg-white"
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
                busy={busy || running}
                canResume={!running && jobHasCheckpoint(job)}
                onStop={handleStop}
                onResume={handleResumeJob}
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
      </div>

      <InventoryPlan inventory={inventory} />
      <ScannerCoverage inventory={inventory} />

      {jobs.some((j) => j.logs_tail.length > 0) && (
        <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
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
                  <pre className="max-h-60 overflow-auto rounded-lg bg-gray-50 dark:bg-black p-4 text-xs leading-relaxed text-gray-700 dark:text-gray-300 whitespace-pre-wrap">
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
