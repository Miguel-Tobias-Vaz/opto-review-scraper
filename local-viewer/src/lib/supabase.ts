import { createClient, type SupabaseClient } from "@supabase/supabase-js";

declare global {
  interface Window {
    SUPABASE_URL?: string;
    SUPABASE_ANON_KEY?: string;
  }
}

export interface Produto {
  id: string;
  loja: string;
  categoria?: string;
  categoria_display?: string;
  nome_limpo?: string;
  nome_original?: string;
  marca?: string;
  modelo?: string;
  preco?: number;
  preco_sem_desconto?: number;
  tem_desconto?: boolean;
  desconto_percentual?: number;
  disponivel?: boolean;
  imagem_url?: string;
  link?: string;
  coletado_em?: string;
  grupo_produto?: string;
  qtd_lojas?: number;
  lojas_lista?: string;
  especificacoes_padronizadas?: Record<string, unknown>;
}

let client: SupabaseClient | null = null;
let configError: string | null = null;

/** Decodifica o claim `role` do JWT sem validar assinatura (só defesa no cliente). */
function jwtRole(token: string): string | null {
  try {
    const part = token.split(".")[1];
    if (!part) return null;
    const b64 = part.replace(/-/g, "+").replace(/_/g, "/");
    const pad = "=".repeat((4 - (b64.length % 4)) % 4);
    const payload = JSON.parse(atob(b64 + pad)) as { role?: string };
    return payload.role ?? null;
  } catch {
    return null;
  }
}

export function getConfigError(): string | null {
  return configError;
}

export function getSupabase(): SupabaseClient | null {
  if (client) return client;
  configError = null;

  const url = window.SUPABASE_URL;
  const key = window.SUPABASE_ANON_KEY;
  if (!url || !key || url.includes("SEU_PROJETO") || key.includes("sua_anon")) {
    configError =
      "Configure local-viewer/public/config.js com SUPABASE_URL e a chave anon (pública).";
    return null;
  }

  const role = jwtRole(key);
  if (role === "service_role") {
    configError =
      "config.js está com a service_role — isso expõe o banco no browser. " +
      "Troque pela anon public key e rotacione a service_role no painel do Supabase.";
    return null;
  }

  client = createClient(url, key);
  return client;
}

/** Preenche qtd_lojas / lojas_lista a partir de grupo_produto */
export function attachLojaCounts(rows: Produto[]): Produto[] {
  const byGrupo = new Map<string, Set<string>>();
  for (const row of rows) {
    const g = row.grupo_produto;
    if (!g) continue;
    if (!byGrupo.has(g)) byGrupo.set(g, new Set());
    byGrupo.get(g)!.add(row.loja);
  }
  return rows.map((row) => {
    const lojasSet = row.grupo_produto ? byGrupo.get(row.grupo_produto) : null;
    const lojas = lojasSet ? [...lojasSet].sort() : [row.loja].filter(Boolean);
    const qtd =
      row.qtd_lojas != null && row.qtd_lojas > 0
        ? Number(row.qtd_lojas)
        : lojas.length;
    return {
      ...row,
      qtd_lojas: qtd,
      lojas_lista: row.lojas_lista || lojas.join(", "),
    };
  });
}

export async function fetchProdutos(): Promise<{
  rows: Produto[];
  error: string | null;
  warning: string | null;
}> {
  // Preferir API local (service_role): no Opto o RLS bloqueia a anon key.
  try {
    const res = await fetch("/api/produtos");
    if (res.ok) {
      const body = (await res.json()) as {
        rows?: Produto[];
        total?: number;
        message?: string;
      };
      const rows = body.rows || [];
      const total = body.total;
      const warning =
        total != null && total > rows.length
          ? `O Supabase tem ${total.toLocaleString("pt-BR")} produtos; ` +
            `o dashboard carregou ${rows.length.toLocaleString("pt-BR")}.`
          : null;
      return { rows: attachLojaCounts(rows), error: null, warning };
    }
    if (res.status !== 404) {
      const body = (await res.json().catch(() => ({}))) as { message?: string };
      return {
        rows: [],
        error: body.message || `API local HTTP ${res.status}`,
        warning: null,
      };
    }
  } catch {
    /* API offline — tenta Supabase direto (anon) */
  }

  const sb = getSupabase();
  if (!sb) {
    return { rows: [], error: getConfigError(), warning: null };
  }

  const pageSize = 1000;
  const maxRows = 20_000;
  const rows: Produto[] = [];
  let total: number | null = null;

  // Schema Opto: anúncios ficam em scraper_latest (payload = row do scraper).
  // Schema flat antigo: tabela produtos com loja/link.
  const probe = await sb.from("scraper_latest").select("id_latest").limit(1);
  const useOpto = !probe.error;

  for (let from = 0; from < maxRows; from += pageSize) {
    const to = Math.min(from + pageSize - 1, maxRows - 1);

    if (useOpto) {
      const { data, error, count } = await sb
        .from("scraper_latest")
        .select("payload,nome_loja,url_produto,nome,categoria,preco,last_seen_at", {
          count: from === 0 ? "exact" : undefined,
        })
        .order("last_seen_at", { ascending: false })
        .range(from, to);

      if (error) return { rows: [], error: error.message, warning: null };
      if (from === 0) total = count;

      const batch = ((data as Array<Record<string, unknown>>) || []).map((row) => {
        const payload = (row.payload as Produto | null) || ({} as Produto);
        const label = String(row.nome_loja || "").toLowerCase();
        const lojaFromLabel =
          label === "kabum"
            ? "kabum"
            : label === "pichau"
              ? "pichau"
              : label === "terabyte"
                ? "terabyte"
                : label;
        const loja = payload.loja || lojaFromLabel;
        return {
          ...payload,
          loja,
          link: payload.link || String(row.url_produto || ""),
          nome_limpo: payload.nome_limpo || String(row.nome || ""),
          categoria_display:
            payload.categoria_display || String(row.categoria || ""),
          preco: payload.preco ?? (row.preco as number | undefined),
          coletado_em:
            payload.coletado_em || String(row.last_seen_at || ""),
        } as Produto;
      });
      rows.push(...batch);
      if (batch.length < pageSize) break;
      continue;
    }

    const { data, error, count } = await sb
      .from("produtos")
      .select("*", { count: from === 0 ? "exact" : undefined })
      .order("coletado_em", { ascending: false })
      .order("id", { ascending: true })
      .range(from, to);

    if (error) return { rows: [], error: error.message, warning: null };
    if (from === 0) total = count;

    const batch = (data as Produto[]) || [];
    rows.push(...batch);
    if (batch.length < pageSize) break;
  }

  const warning =
    total != null && total > rows.length
      ? `O Supabase tem ${total.toLocaleString("pt-BR")} produtos; ` +
        `o dashboard carregou o limite de ${rows.length.toLocaleString("pt-BR")}.`
      : null;

  return { rows: attachLojaCounts(rows), error: null, warning };
}

/** Apaga todos os produtos via API local (usa service_role só no server.py). */
export async function wipeProdutos(): Promise<{ ok: boolean; message: string }> {
  const res = await fetch("/api/supabase/wipe", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm: "APAGAR" }),
  });
  const body = (await res.json().catch(() => ({}))) as {
    ok?: boolean;
    message?: string;
  };
  if (!res.ok) {
    return {
      ok: false,
      message: body.message || `HTTP ${res.status}`,
    };
  }
  return { ok: true, message: body.message || "Banco limpo." };
}
