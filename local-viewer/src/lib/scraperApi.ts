export type StoreOption = "pichau" | "terabyte" | "kabum";
export type ModeOption =
  | "incremental"
  | "complete"
  | "simple"
  | "inventory"
  | "scanner"
  | "analyst";

export interface ScraperJob {
  id: string;
  store: string;
  mode: string;
  categories: string[] | null;
  running: boolean;
  percent: number;
  category: string | null;
  page: number | null;
  scroll_pass: number | null;
  collected: number | null;
  complete?: number | null;
  updated?: number | null;
  ignored?: number | null;
  errors?: number | null;
  category_index?: number;
  category_total?: number;
  started_at: string | null;
  finished_at: string | null;
  exit_code: number | null;
  message: string;
  logs_tail: string[];
}

export interface InventoryCategory {
  itens: number;
  itens_anunciados: number | null;
  itens_contados: number;
  paginas: number;
  esgotados: number;
  erro: string | null;
  campos?: Record<string, number>;
  specs?: {
    amostras: number;
    media_campos: number;
    chaves: Record<string, number>;
  };
}

export interface StoreInventory {
  loja: string;
  modo: string;
  gerado_em: string;
  concluido: boolean;
  total_itens: number;
  total_esgotados: number;
  total_paginas: number;
  duracao_seg?: number;
  categorias: Record<string, InventoryCategory>;
}

export interface ScraperCheckpoint {
  store: string;
  suffix: string;
  mode: string | null;
  category: string | null;
  page: number | null;
  scroll_pass: number | null;
  collected: number | null;
  updated_at: string | null;
}

export interface ScraperHealth {
  local_json: Record<string, number>;
  supabase: Record<string, number>;
  supabase_error?: string | null;
  lag: Array<{
    store: string;
    local_json: number;
    supabase: number;
    diff: number;
    hint: string;
  }>;
  blocks: Array<{
    store: string;
    running?: boolean;
    samples: string[];
  }>;
}

export interface ScraperStatus {
  running: boolean;
  percent: number;
  jobs: ScraperJob[];
  message: string;
  store: string | null;
  mode: string | null;
  category: string | null;
  page: number | null;
  scroll_pass: number | null;
  collected: number | null;
  started_at: string | null;
  finished_at: string | null;
  exit_code: number | null;
  logs_tail: string[];
  inventory: Record<string, StoreInventory>;
  checkpoints?: ScraperCheckpoint[];
  health?: ScraperHealth;
  server_version?: number;
}

const BASE = "/api/scraper";

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, init);
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    let message = body || `HTTP ${res.status}`;
    try {
      const parsed = JSON.parse(body) as { message?: string };
      if (parsed.message) message = parsed.message;
    } catch {
      /* corpo n�o-JSON: usa o texto cru */
    }
    throw new Error(message);
  }
  return res.json();
}

export function getStatus(): Promise<ScraperStatus> {
  return req<ScraperStatus>("/status");
}

export interface ScraperRun {
  run_id: string;
  job_id: string;
  store: string;
  mode: string | null;
  categories: string[] | null;
  resume: boolean;
  started_at: string | null;
  finished_at: string | null;
  duration_sec: number | null;
  exit_code: number | null;
  status: string;
  message: string;
  collected: number | null;
  ignored: number | null;
  sold_out: number | null;
  pdp_failures: number | null;
  by_category: Record<string, number>;
  log_file: string;
}

export interface ScraperRunsResponse {
  ok: boolean;
  total: number;
  by_store: Record<string, number>;
  by_status: Record<string, number>;
  runs: ScraperRun[];
}

export function getRuns(): Promise<ScraperRunsResponse> {
  return req<ScraperRunsResponse>("/runs");
}

export interface AnalystResumo {
  new: number;
  changed: number;
  unchanged: number;
  missing: number;
  broken_categories: Array<{ categoria?: string; url?: string; erro?: string }>;
  categorias_ok?: number;
  cards_vistos?: number;
}

export interface AnalystReport {
  loja: string;
  modo: string;
  rodado_em: string;
  concluido: boolean;
  duracao_seg?: number;
  resumo: AnalystResumo;
  categorias?: Record<string, unknown>;
  itens_amostra?: Array<{
    link: string;
    categoria?: string | null;
    status: string;
    nome?: string | null;
    preco?: number | null;
  }>;
  itens_total?: number;
  missing_hoje?: number;
  missing_amostra?: Array<{
    link: string;
    categoria?: string | null;
    nome?: string | null;
  }>;
}

export interface AnalystReportsResponse {
  ok: boolean;
  reports: Record<string, AnalystReport>;
}

export function getAnalystReports(): Promise<AnalystReportsResponse> {
  return req<AnalystReportsResponse>("/analyst");
}

export interface QuarantineStore {
  loja: string;
  total: number;
  atualizado_em?: string;
  amostra: Array<{
    link: string;
    categoria?: string | null;
    motivo?: string | null;
    marcado_em?: string | null;
  }>;
}

export interface QuarantineResponse {
  ok: boolean;
  quarantine: Record<string, QuarantineStore>;
}

export function getQuarantine(): Promise<QuarantineResponse> {
  return req<QuarantineResponse>("/quarantine");
}

export async function getRunLog(runId: string): Promise<{
  ok: boolean;
  run_id: string;
  meta: ScraperRun | null;
  truncated: boolean;
  log: string;
}> {
  const res = await fetch(`${BASE}/runs/${encodeURIComponent(runId)}/log`);
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new Error(body || `HTTP ${res.status}`);
  }
  return res.json();
}

export function startScraper(opts: {
  stores: StoreOption[];
  mode: ModeOption;
  fresh: boolean;
  resume?: boolean;
  onlyComplete?: boolean;
  workersPerStore?: number;
  categories?: string[] | null;
  suffix?: string;
}): Promise<{ ok: boolean; message: string }> {
  return req("/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(opts),
  });
}

export function stopScraper(
  jobId?: string
): Promise<{ ok: boolean; message: string }> {
  return req("/stop", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(jobId ? { jobId } : {}),
  });
}
