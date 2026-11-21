import { useEffect, useState } from "react";
import { Play, Square, Loader2, Terminal, Zap, RotateCcw } from "lucide-react";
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
  categoriasDaLoja,
} from "../../lib/format";
import { InventoryPlan, ScannerCoverage } from "./InventoryPlan";

const STORES: StoreOption[] = ["pichau", "terabyte", "kabum"];

const MODES: { value: ModeOption; label: string; short: string; group: string }[] = [
  {
    value: "incremental",
    label: "Incremental",
    group: "Comparação",
    short: "Atualiza preço e ficha só do que é novo ou mudou.",
  },
  {
    value: "complete",
    label: "Completo",
    group: "Comparação",
    short: "Relê a ficha de todos os produtos.",
  },
  {
    value: "simple",
    label: "Simples",
    group: "Medição",
    short: "Só nome, preço e imagem da vitrine.",
  },
  {
    value: "scanner",
    label: "Scanner",
    group: "Medição",
    short: "Mede quantos dados cada loja entrega.",
  },
];

const MODE_GROUPS = ["Comparação", "Medição"] as const;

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

function ProgressRing({
  percent,
  done,
  total,
  ringId,
}: {
  percent: number;
  done: number;
  total: number;
  ringId: string;
}) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const offset = c - (Math.min(100, Math.max(0, percent)) / 100) * c;
  return (
    <div className="relative h-36 w-36 shrink-0">
      <svg viewBox="0 0 128 128" className="h-full w-full -rotate-90">
        <defs>
          <linearGradient id={ringId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#38bdf8" />
            <stop offset="100%" stopColor="#a78bfa" />
          </linearGradient>
        </defs>
        <circle
          cx="64"
          cy="64"
          r={r}
          fill="none"
          stroke="currentColor"
          className="text-gray-200 dark:text-neutral-800"
          strokeWidth="10"
        />
        <circle
          cx="64"
          cy="64"
          r={r}
          fill="none"
          stroke={`url(#${ringId})`}
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={c}
          strokeDashoffset={offset}
          className="transition-[stroke-dashoffset] duration-700"
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-3xl font-bold tabular-nums text-gray-900 dark:text-white">
          {percent.toFixed(0)}%
        </span>
        <span className="text-xs tabular-nums text-gray-500 dark:text-gray-400">
          {done} / {total}
        </span>
        <span className="text-[10px] text-gray-400 dark:text-gray-500">
          categorias
        </span>
      </div>
    </div>
  );
}

function MetricCard({
  label,
  value,
  alert,
}: {
  label: string;
  value: string;
  alert?: boolean;
}) {
  return (
    <div className="rounded-lg border border-gray-200 dark:border-neutral-800 bg-gray-50 dark:bg-neutral-900 px-3 py-2.5">
      <p className="text-[10px] font-semibold uppercase tracking-wider text-gray-500 dark:text-gray-400">
        {label}
      </p>
      <p
        className={`mt-0.5 text-lg font-bold tabular-nums ${
          alert
            ? "text-red-600 dark:text-red-400"
            : "text-gray-900 dark:text-white"
        }`}
      >
        {value}
      </p>
    </div>
  );
}

function ignoredOf(job: ScraperJob): number {
  if (job.ignored != null) return job.ignored;
  return job.logs_tail.filter((l) => /UNCHANGED.+skip|Ignorado \(/.test(l)).length;
}

function errorsOf(job: ScraperJob): number {
  if (job.errors != null) return job.errors;
  return job.logs_tail.filter((l) => / \| ERROR \| |^ERROR:/.test(l)).length;
}

function StoreColetaProgress({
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
  const coletados = job.collected || 0;
  const atualizados = job.updated ?? null;
  const puladas = ignoredOf(job);
  const erros = errorsOf(job);
  const planned = categoriasDaLoja(job.store, job.categories);
  const catTotal = planned.length;
  const catIndex = job.category
    ? planned.indexOf(job.category)
    : job.category_index ?? -1;
  const catDone =
    !job.running && job.exit_code === 0
      ? catTotal
      : catIndex >= 0
        ? catIndex + 1
        : 0;
  const inicioMs = job.started_at ? new Date(job.started_at).getTime() : 0;
  const elapsedMin =
    inicioMs && !Number.isNaN(inicioMs)
      ? Math.max(
          0,
          ((job.running || !job.finished_at
            ? Date.now()
            : new Date(job.finished_at).getTime()) -
            inicioMs) /
            60000
        )
      : 0;
  const processados = coletados + puladas;
  const velocidade =
    elapsedMin >= 0.15 && processados > 0
      ? `${(processados / elapsedMin).toFixed(1)}/min`
      : "—";
  const processando = [
    job.category ? labelCategoria(job.category) : job.running ? "iniciando…" : null,
    job.page != null ? `p.${job.page}` : null,
    job.scroll_pass != null ? `scroll ${job.scroll_pass}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const barMax = Math.max(processados, 1);
  const barPct = Math.min(100, (coletados / barMax) * 100);

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
      <div className="mb-4 flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            {STORE_LABELS[job.store] || job.store}
          </h3>
          <p className="text-xs text-gray-500 dark:text-gray-400">
            {job.mode}
            {job.running ? " · rodando" : job.message ? ` · ${job.message}` : ""}
          </p>
        </div>
        {job.running ? (
          <button
            onClick={() => onStop(job.id)}
            disabled={busy}
            title="Parar esta loja"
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

      <div className="flex flex-col gap-5 sm:flex-row sm:items-center">
        <ProgressRing
          percent={percent}
          done={catDone}
          total={Math.max(catTotal, 1)}
          ringId={`coleta-ring-${job.id}`}
        />
        <div className="min-w-0 flex-1">
          <div className="flex items-baseline justify-between gap-2">
            <span className="text-sm text-gray-600 dark:text-gray-400">
              Produtos coletados
            </span>
            <span className="text-lg font-bold tabular-nums text-gray-900 dark:text-white">
              {num(coletados)}
            </span>
          </div>
          <div className="mt-2 h-2.5 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-neutral-800">
            <div
              className="h-2.5 rounded-full bg-brand-500 transition-all duration-700"
              style={{
                width: `${Math.max(barPct, coletados > 0 ? 4 : 0)}%`,
              }}
            />
          </div>
          <p className="mt-2 text-xs text-gray-500 dark:text-gray-400">
            {job.running ? job.message || "Rodando." : job.message}
            {atualizados != null
              ? ` · ${num(atualizados)} já estavam no banco e foram atualizados`
              : ""}
          </p>
        </div>
      </div>

      <div className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7">
        <MetricCard label="Coletados" value={num(coletados)} />
        <MetricCard
          label="Ficha 100%"
          value={
            job.complete == null
              ? "—"
              : coletados > 0
                ? `${num(job.complete)} (${Math.round((job.complete / Math.max(coletados, job.complete)) * 100)}%)`
                : num(job.complete)
          }
        />
        <MetricCard
          label="Atualizados"
          value={atualizados == null ? "—" : num(atualizados)}
        />
        <MetricCard label="Velocidade" value={velocidade} />
        <MetricCard label="Rodando" value={job.started_at ? tempo : "—"} />
        <MetricCard label="Puladas" value={num(puladas)} />
        <MetricCard label="Erros" value={num(erros)} alert={erros > 0} />
      </div>

      {processando && (
        <p className="mt-4 truncate text-sm text-gray-600 dark:text-gray-300">
          Processando:{" "}
          <span className="font-semibold text-gray-900 dark:text-white">
            {processando}
          </span>
        </p>
      )}
    </div>
  );
}

export function ScraperPanel({ status, apiOffline, onChanged }: ScraperPanelProps) {
  const [stores, setStores] = useState<StoreOption[]>(["pichau", "terabyte"]);
  const [mode, setMode] = useState<ModeOption>("incremental");
  const [fresh, setFresh] = useState(false);
  const [onlyComplete, setOnlyComplete] = useState(true);
  const [duasCategorias, setDuasCategorias] = useState(false);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const running = status?.running ?? false;
  const jobs = status?.jobs ?? [];
  const inventory = status?.inventory ?? {};
  const checkpoints = status?.checkpoints ?? [];

  useCronometro(running);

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
        onlyComplete,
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
        onlyComplete,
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
          API local não encontrada. Rode <code className="font-mono">iniciar.bat</code>{" "}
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
                    ? "border-brand-500 bg-brand-500/15 text-white"
                    : "border-gray-200 dark:border-neutral-800 text-gray-600 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-neutral-900"
                }`}
              >
                {STORE_LABELS[s]}
              </button>
            );
          })}
        </div>

        <div className="mt-5">
          <span className="mb-2 block text-sm text-gray-600 dark:text-gray-400">
            Modo
          </span>
          <div className="space-y-3">
            {MODE_GROUPS.map((group) => (
              <div key={group}>
                <p className="mb-1 text-[11px] font-medium uppercase tracking-wide text-gray-500">
                  {group}
                </p>
                <div className="space-y-1">
                  {MODES.filter((m) => m.group === group).map((m) => {
                    const selected = mode === m.value;
                    return (
                      <button
                        key={m.value}
                        type="button"
                        disabled={running}
                        onClick={() => setMode(m.value)}
                        className={`flex w-full items-baseline justify-between gap-4 rounded-lg border px-3 py-2 text-left transition-colors disabled:opacity-50 ${
                          selected
                            ? "border-brand-500 bg-brand-500/15"
                            : "border-gray-200 dark:border-neutral-800 hover:bg-gray-50 dark:hover:bg-neutral-900"
                        }`}
                      >
                        <span
                          className={`shrink-0 text-sm font-medium ${
                            selected
                              ? "text-white"
                              : "text-gray-800 dark:text-gray-100"
                          }`}
                        >
                          {m.label}
                        </span>
                        <span className="text-xs text-gray-500 dark:text-gray-400">
                          {m.short}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        </div>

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
          <label className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-400">
            <input
              type="checkbox"
              checked={onlyComplete}
              disabled={running}
              onChange={(e) => setOnlyComplete(e.target.checked)}
              className="h-4 w-4 rounded accent-neutral-100"
            />
            Enviar ao banco só produtos com ficha 100% completa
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
              className="flex items-center gap-2 rounded-full border border-neutral-600 bg-neutral-950 px-5 py-2.5 text-sm font-semibold text-white hover:border-brand-400 hover:bg-neutral-900 transition-colors disabled:opacity-50"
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
                  className="flex items-center gap-2 rounded-full bg-brand-500 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-brand-600 transition-colors disabled:opacity-50"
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
                className={`flex items-center gap-2 px-5 py-2.5 text-sm font-semibold shadow-sm transition-colors disabled:opacity-50 ${
                  canResumeSelected
                    ? "rounded-full border border-neutral-600 bg-neutral-950 text-gray-100 hover:border-brand-400 hover:bg-neutral-900"
                    : "rounded-full bg-brand-500 text-white hover:bg-brand-600"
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
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-brand-400 opacity-75" />
                <span className="relative inline-flex h-2.5 w-2.5 rounded-full bg-brand-500" />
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

      {jobs.length === 0 ? (
        <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Progresso da coleta
          </h3>
          <p className="mt-2 text-sm text-gray-500 dark:text-gray-400">
            {status?.message || "Nenhuma loja em execução."}
          </p>
        </div>
      ) : (
        <div className="grid gap-6 xl:grid-cols-2">
          {jobs.map((job) => (
            <StoreColetaProgress
              key={job.id}
              job={job}
              busy={busy}
              canResume={!running && jobHasCheckpoint(job)}
              onStop={handleStop}
              onResume={handleResumeJob}
            />
          ))}
        </div>
      )}

      <p className="text-xs text-gray-400 dark:text-gray-500">
        {Object.keys(inventory).length > 0
          ? "Percentual ponderado pelo inventário: categorias grandes pesam mais."
          : "Sem inventário, cada categoria pesa igual."}
      </p>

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
