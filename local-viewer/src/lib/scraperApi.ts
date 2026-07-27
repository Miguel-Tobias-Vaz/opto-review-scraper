export type StoreOption = "pichau" | "terabyte" | "kabum";
export type ModeOption =
  | "incremental"
  | "complete"
  | "simple"
  | "inventory"
  | "scanner";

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
      /* corpo não-JSON: usa o texto cru */
    }
    throw new Error(message);
  }
  return res.json();
}

export function getStatus(): Promise<ScraperStatus> {
  return req<ScraperStatus>("/status");
}

export function startScraper(opts: {
  stores: StoreOption[];
  mode: ModeOption;
  fresh: boolean;
  resume?: boolean;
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
