export function money(value: unknown): string {
  if (value == null || value === "") return "—";
  return Number(value).toLocaleString("pt-BR", {
    style: "currency",
    currency: "BRL",
  });
}

export function fmtDate(value?: string | null): string {
  if (!value) return "—";
  return new Date(value).toLocaleString("pt-BR");
}

export function timeAgo(value?: string | null): string {
  if (!value) return "—";
  const diff = Date.now() - new Date(value).getTime();
  const min = Math.floor(diff / 60000);
  if (min < 1) return "agora";
  if (min < 60) return `${min} min atrás`;
  const h = Math.floor(min / 60);
  if (h < 24) return `${h} h atrás`;
  const d = Math.floor(h / 24);
  return `${d} dia(s) atrás`;
}

/** Rótulos amigáveis para chaves de especificacoes_padronizadas */
const SPEC_LABELS: Record<string, string> = {
  marca: "Marca",
  modelo: "Modelo",
  dpi: "DPI",
  sensor: "Sensor",
  switch: "Switch",
  formato: "Formato",
  conectividade: "Conectividade",
  rgb: "RGB / Iluminação",
  peso: "Peso",
  cabo: "Cabo",
  botoes: "Botões",
  socket: "Socket",
  nucleos: "Núcleos",
  threads: "Threads",
  frequencia_ghz: "Frequência",
  cache: "Cache",
  tdp: "TDP",
  tipo_ddr: "Tipo de memória",
  capacidade: "Capacidade",
  velocidade_mhz: "Frequência (MHz)",
  latencia: "Latência (CL)",
  vram_gb: "VRAM",
  chipset: "Chipset",
  interface: "Interface",
  potencia_w: "Potência",
  certificacao: "Certificação",
  polling_rate: "Polling rate",
  bateria: "Bateria",
  velocidade_leitura: "Leitura",
  modular: "Modular",
  tamanho_tela: "Tamanho da tela",
  resolucao: "Resolução",
  taxa_atualizacao: "Taxa de atualização",
  painel: "Painel",
  tempo_resposta: "Tempo de resposta",
  leitura: "Leitura",
  gravacao: "Gravação",
  form_factor: "Formato",
  chipset_placa: "Chipset",
  slots_ram: "Slots de RAM",
  sku: "SKU",
  ean: "EAN",
  garantia: "Garantia",
  altura: "Altura",
  largura: "Largura",
  comprimento: "Comprimento",
  fabricante: "Fabricante",
};

export function labelSpec(key: string): string {
  if (SPEC_LABELS[key]) return SPEC_LABELS[key];
  return String(key)
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatSpecValue(value: unknown): string {
  if (value == null || value === "") return "—";
  if (typeof value === "boolean") return value ? "Sim" : "Não";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}

export function specsEntries(
  specs?: Record<string, unknown> | null
): [string, unknown][] {
  if (!specs || typeof specs !== "object") return [];
  return Object.entries(specs).filter(([, v]) => {
    if (v == null || v === "") return false;
    if (typeof v === "object" && !Array.isArray(v) && !Object.keys(v as object).length)
      return false;
    return true;
  });
}

export const STORE_LABELS: Record<string, string> = {
  kabum: "Kabum",
  pichau: "Pichau",
  terabyte: "Terabyte",
  all: "Todas as lojas",
};

/** Mesmas chaves de scraper/config/categories.py */
export const CATEGORY_LABELS: Record<string, string> = {
  mouse: "Mouse",
  teclado: "Teclado",
  fone_de_ouvido: "Headset",
  microfone: "Microfone",
  controle: "Controle",
  monitores: "Monitor",
  processadores: "Processador",
  placa_mae: "Placa Mãe",
  memorias: "Memória RAM",
  placa_de_video: "Placa de Vídeo",
  ssd: "Armazenamento",
  ssd_m2: "Armazenamento",
  armazenamento: "Armazenamento",
  fonte: "Fonte",
  cooler: "Cooler",
  fans: "Fans",
  gabinete: "Gabinete",
};

/** Ordem das categorias por loja — igual a scraper/config/categories.py */
export const STORE_CATEGORIES: Record<string, string[]> = {
  pichau: [
    "teclado",
    "fone_de_ouvido",
    "mouse",
    "microfone",
    "controle",
    "monitores",
    "processadores",
    "placa_mae",
    "memorias",
    "placa_de_video",
    "ssd",
    "fonte",
    "cooler",
    "fans",
    "gabinete",
  ],
  kabum: [
    "teclado",
    "fone_de_ouvido",
    "mouse",
    "microfone",
    "controle",
    "monitores",
    "processadores",
    "placa_mae",
    "memorias",
    "placa_de_video",
    "ssd",
    "ssd_m2",
    "fonte",
    "cooler",
    "fans",
    "gabinete",
  ],
  terabyte: [
    "mouse",
    "teclado",
    "monitores",
    "fone_de_ouvido",
    "microfone",
    "controle",
    "processadores",
    "placa_de_video",
    "placa_mae",
    "memorias",
    "ssd",
    "armazenamento",
    "fonte",
    "cooler",
    "fans",
    "gabinete",
  ],
};

export function categoriasDaLoja(
  store: string,
  subset?: string[] | null
): string[] {
  if (subset && subset.length > 0) return subset;
  return STORE_CATEGORIES[store] || [];
}

export function labelCategoria(key?: string | null): string {
  if (!key) return "—";
  return CATEGORY_LABELS[key] || labelSpec(key);
}

export function num(value: number | null | undefined): string {
  if (value == null) return "—";
  return value.toLocaleString("pt-BR");
}

export function duracao(seconds?: number | null): string {
  if (seconds == null) return "—";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  const totalMin = Math.floor(seconds / 60);
  if (totalMin < 60) {
    const rest = Math.round(seconds % 60);
    return rest ? `${totalMin}min ${rest}s` : `${totalMin}min`;
  }
  const h = Math.floor(totalMin / 60);
  const min = totalMin % 60;
  return min ? `${h}h ${min}min` : `${h}h`;
}

/** Tempo decorrido entre duas datas ISO. Sem `end`, conta até agora. */
export function duracaoEntre(
  start?: string | null,
  end?: string | null
): string {
  if (!start) return "—";
  const inicio = new Date(start).getTime();
  if (Number.isNaN(inicio)) return "—";
  const fim = end ? new Date(end).getTime() : Date.now();
  if (Number.isNaN(fim)) return "—";
  return duracao(Math.max(0, (fim - inicio) / 1000));
}

/** Espelho de scraper/config/recommendation_specs.py — ficha 100%. */
export const RECOMMENDATION_SPEC_ORDER: Record<string, string[]> = {
  mouse: ["marca", "modelo", "sensor", "dpi", "peso", "conectividade", "polling_rate"],
  teclado: ["marca", "modelo", "switch", "formato", "conectividade"],
  fone_de_ouvido: ["marca", "modelo", "conectividade", "peso", "bateria"],
  monitores: [
    "marca",
    "modelo",
    "tamanho_tela",
    "resolucao",
    "taxa_atualizacao",
    "painel",
  ],
  processadores: ["marca", "modelo", "socket", "nucleos", "frequencia_ghz"],
  placa_mae: ["marca", "modelo", "socket", "formato"],
  memorias: ["marca", "modelo", "tipo_ddr", "capacidade", "velocidade_mhz"],
  placa_de_video: ["marca", "modelo", "vram_gb"],
  ssd: ["marca", "modelo", "capacidade", "formato", "velocidade_leitura"],
  ssd_m2: ["marca", "modelo", "capacidade", "formato", "velocidade_leitura"],
  fonte: ["marca", "modelo", "potencia_w", "certificacao", "formato"],
  microfone: ["marca", "modelo", "conectividade"],
  controle: ["marca", "modelo", "conectividade"],
  cooler: ["marca", "modelo", "socket"],
  fans: ["marca", "modelo"],
  gabinete: ["marca", "modelo", "formato"],
  armazenamento: ["marca", "modelo", "capacidade", "formato"],
};

const DISPLAY_TO_CATEGORY: Record<string, string> = Object.fromEntries(
  Object.entries(CATEGORY_LABELS).map(([key, label]) => [label.toLowerCase(), key])
);

export function normalizeCategoriaKey(categoria?: string | null): string | null {
  if (!categoria) return null;
  const raw = categoria.trim().toLowerCase();
  if (RECOMMENDATION_SPEC_ORDER[raw]) return raw;
  const mapped = DISPLAY_TO_CATEGORY[raw];
  if (mapped && RECOMMENDATION_SPEC_ORDER[mapped]) return mapped;
  return raw;
}

function specFilled(value: unknown): boolean {
  if (value == null || value === "") return false;
  if (typeof value === "boolean" || typeof value === "number") return true;
  if (typeof value === "string") return Boolean(value.trim());
  return true;
}

export function fichaRecommendationComplete(
  categoria?: string | null,
  specs?: Record<string, unknown> | null
): boolean {
  const key = normalizeCategoriaKey(categoria);
  if (!key) return false;
  const fields = RECOMMENDATION_SPEC_ORDER[key];
  if (!fields) return true;
  if (!specs) return false;
  return fields.every((field) => specFilled(specs[field]));
}

export type FichaCoverageCell = { total: number; complete: number };

export function computeFichaCoverage(
  rows: Array<{
    loja?: string;
    categoria?: string;
    categoria_display?: string;
    especificacoes_padronizadas?: Record<string, unknown>;
  }>
): {
  total: number;
  complete: number;
  byStore: Record<string, FichaCoverageCell>;
  byCategory: Record<string, FichaCoverageCell & { byStore: Record<string, FichaCoverageCell> }>;
} {
  const byStore: Record<string, FichaCoverageCell> = {};
  const byCategory: Record<
    string,
    FichaCoverageCell & { byStore: Record<string, FichaCoverageCell> }
  > = {};
  let complete = 0;

  for (const row of rows) {
    const store = row.loja || "?";
    const cat = normalizeCategoriaKey(row.categoria || row.categoria_display) || "?";
    const ok = fichaRecommendationComplete(cat, row.especificacoes_padronizadas);
    if (ok) complete += 1;
    byStore[store] = byStore[store] || { total: 0, complete: 0 };
    byStore[store].total += 1;
    if (ok) byStore[store].complete += 1;
    if (!byCategory[cat]) {
      byCategory[cat] = { total: 0, complete: 0, byStore: {} };
    }
    byCategory[cat].total += 1;
    if (ok) byCategory[cat].complete += 1;
    byCategory[cat].byStore[store] = byCategory[cat].byStore[store] || {
      total: 0,
      complete: 0,
    };
    byCategory[cat].byStore[store].total += 1;
    if (ok) byCategory[cat].byStore[store].complete += 1;
  }

  return { total: rows.length, complete, byStore, byCategory };
}

export function pct(part: number, total: number): string {
  if (!total) return "—";
  return `${((part / total) * 100).toFixed(1)}%`;
}

export function missingFichaFields(
  categoria?: string | null,
  specs?: Record<string, unknown> | null
): string[] {
  const key = normalizeCategoriaKey(categoria);
  if (!key) return [];
  const fields = RECOMMENDATION_SPEC_ORDER[key];
  if (!fields) return [];
  return fields.filter((field) => !specFilled(specs?.[field]));
}

type FichaVerifyRow = {
  id?: string;
  loja?: string;
  categoria?: string;
  categoria_display?: string;
  nome_limpo?: string;
  nome_original?: string;
  link?: string;
  grupo_produto?: string;
  especificacoes_padronizadas?: Record<string, unknown>;
};

export type FichaFieldHit = {
  loja: string;
  nome: string;
  link?: string;
  field: string;
  value: unknown;
};

export type FichaVerifySample = {
  id: string;
  nome: string;
  loja: string;
  link?: string;
  categoria: string;
  nota: string;
  hits: FichaFieldHit[];
};

export type FichaVerifyGroup = {
  id: string;
  title: string;
  detail: string;
  rank: number;
  total: number;
  samples: FichaVerifySample[];
};

export type FichaVerifyReport = {
  incompleteProducts: number;
  closableFromOtherStore: number;
  groups: FichaVerifyGroup[];
};

function sameListing(a: FichaVerifyRow, b: FichaVerifyRow): boolean {
  if (a === b) return true;
  if (a.id && b.id && a.id === b.id) return true;
  return Boolean(a.link && b.link && a.link === b.link && a.loja === b.loja);
}

function hitsForField(
  row: FichaVerifyRow,
  siblings: FichaVerifyRow[],
  field: string
): FichaFieldHit[] {
  const hits: FichaFieldHit[] = [];
  for (const sib of siblings) {
    if (sameListing(row, sib)) continue;
    const value = sib.especificacoes_padronizadas?.[field];
    if (!specFilled(value)) continue;
    hits.push({
      loja: sib.loja || "?",
      nome: sib.nome_limpo || sib.nome_original || "",
      link: sib.link,
      field,
      value,
    });
  }
  return hits;
}

/** Grupo montado com cor/gênero da Kabum, sem código de modelo. */
function weakGrupo(grupo?: string): boolean {
  if (!grupo) return false;
  const last = grupo.split("|").pop() || "";
  if (/\d/.test(last)) return false;
  return /unissex|masculino|feminino|(?:^|-)unico$/.test(last);
}

function suggestFromTitle(categoria: string, field: string, nome: string): string | null {
  const tl = nome.toLowerCase();
  if (field === "conectividade" && (categoria === "teclado" || categoria === "mouse" || categoria === "fone_de_ouvido" || categoria === "microfone" || categoria === "controle")) {
    const parts: string[] = [];
    if (/bluetooth|\bbt\b/.test(tl)) parts.push("Bluetooth");
    if (/usb[\s-]?c|type[\s-]?c/.test(tl)) parts.push("USB-C");
    else if (/\busb\b/.test(tl)) parts.push("USB");
    if (/sem\s*fio|wireless|2\.4\s*ghz|lightspeed/.test(tl)) parts.push("Sem fio");
    if (/p2|3[.,]5\s*mm|jack/.test(tl)) parts.push("P2 (3,5 mm)");
    return parts.length ? parts.join(", ") : null;
  }
  if (field === "formato" && categoria === "teclado") {
    const pct = tl.match(/\b(\d{2})\s*%/);
    if (pct) return `${pct[1]}%`;
    if (/\btkl\b|tenkeyless/.test(tl)) return "TKL";
    if (/full[\s-]?size|com\s+numpad/.test(tl)) return "Full-size";
    if (/\bcompacto\b|\bcompact\b/.test(tl)) return "Compacto";
    return null;
  }
  if (field === "switch" && categoria === "teclado") {
    if (/semi[\s-]?mec/.test(tl)) return "Semi-mecânico";
    if (/\bmec[aâ]nic/.test(tl)) return "Mecânico";
    if (/membrana|dome|de\s+borracha/.test(tl)) return "Membrana";
    if (/\boptical\b|\bóptic/.test(tl)) return "Óptico";
    return null;
  }
  if (field === "formato" && (categoria === "placa_mae" || categoria === "gabinete")) {
    if (/\be-?atx\b/.test(tl)) return "E-ATX";
    if (/\bmini[\s-]?itx\b|\bitx\b/.test(tl)) return "Mini-ITX";
    if (/\bmatx\b|\bm-atx\b|\bmicro[\s-]?atx\b/.test(tl)) return "mATX";
    if (/\batx\b/.test(tl)) return "ATX";
    return null;
  }
  if (field === "formato" && categoria === "fonte") {
    if (/\bsfx\b/.test(tl)) return "SFX";
    if (/\batx\b/.test(tl)) return "ATX";
    return null;
  }
  if (field === "formato" && (categoria === "ssd" || categoria === "ssd_m2" || categoria === "armazenamento")) {
    if (/\bm\.?\s*2\b|\bnvme\b/.test(tl)) return "M.2";
    if (/2[.,]5\s*(?:"|''|pol)/.test(tl)) return '2,5"';
    return null;
  }
  if (field === "socket" && (categoria === "placa_mae" || categoria === "processadores" || categoria === "cooler")) {
    const m = tl.match(/\b(am[45]|lga\s*\d{4,5}|s?tr\d|s?trx\d|fm\d+)\b/i);
    if (!m) return null;
    return m[1].toUpperCase().replace(/\s/g, "");
  }
  if (field === "polling_rate" && categoria === "mouse") {
    const k = tl.match(/\b([1248])\s*k(?:hz)?\b/);
    if (k && /polling|hz|report/.test(tl)) return String(Number(k[1]) * 1000);
    const hz = tl.match(/(?<![.\d])(\d{3,5})\s*hz\b/);
    if (hz) {
      const n = Number(hz[1]);
      if (n >= 125 && n <= 8000) return String(n);
    }
    return null;
  }
  if (field === "dpi" && categoria === "mouse") {
    const m = tl.match(/(\d{3,5})\s*dpi/);
    if (m) return m[1];
    const hero = tl.match(/hero\s*(\d{2})\s*k/);
    if (hero) return String(Number(hero[1]) * 1000);
    return null;
  }
  if (field === "peso" && (categoria === "mouse" || categoria === "fone_de_ouvido")) {
    const labeled = tl.match(/peso[^,\d]{0,28}(\d{2,3})\s*(?:g|gr|gramas?)\b/);
    if (labeled) return `${Number(labeled[1])} g`;
    if (categoria === "mouse") {
      const bare = tl.match(/(?<![.\d])(\d{2,3})\s*(?:g|gr|gramas?)\b/);
      if (bare) return `${Number(bare[1])} g`;
    }
    return null;
  }
  if (field === "bateria" && categoria === "fone_de_ouvido") {
    const mah = tl.match(/(\d{3,5})\s*mah\b/);
    if (mah) return `${Number(mah[1])} mAh`;
    const horas = tl.match(/(?:autonomia|bateria|dura[cç][aã]o)[^\d]{0,24}(\d{1,3})\s*h(?:oras?)?\b/);
    if (horas) return `${Number(horas[1])} h`;
    return null;
  }
  if (field === "potencia_w" && categoria === "fonte") {
    const m = tl.match(/(\d{3,5})\s*w\b/);
    return m ? m[1] : null;
  }
  if (field === "certificacao" && categoria === "fonte") {
    const m = tl.match(/80\s*plus\s*(gold|silver|bronze|platinum|titanium|white)?/);
    if (!m) return null;
    return m[1] ? `80 Plus ${m[1][0].toUpperCase()}${m[1].slice(1)}` : "80 Plus";
  }
  if (field === "velocidade_leitura" && (categoria === "ssd" || categoria === "ssd_m2" || categoria === "armazenamento")) {
    const labeled = tl.match(/(?:leitura|\bread)\b[^\d]{0,20}([\d]+(?:[.,]\d+)?)\s*(mb|gb)\s*\/?\s*s/);
    if (labeled) return `${labeled[1].replace(",", ".")} ${labeled[2].toUpperCase()}/s`;
    const speeds = [...tl.matchAll(/([\d]+(?:[.,]\d+)?)\s*(mb|gb)\s*\/?\s*s/g)];
    if (speeds.length === 1) {
      return `${speeds[0][1].replace(",", ".")} ${speeds[0][2].toUpperCase()}/s`;
    }
    return null;
  }
  if (field === "tipo_ddr" && categoria === "memorias") {
    const m = tl.match(/ddr\s*([45])\b/);
    return m ? `ddr${m[1]}` : null;
  }
  if (field === "capacidade" && categoria === "memorias") {
    const m = tl.match(/(\d+)\s*gb(?!\s*\/\s*s)/);
    return m ? `${m[1]}GB` : null;
  }
  if (field === "velocidade_mhz" && categoria === "memorias") {
    const m = tl.match(/(\d{3,5})\s*mhz/);
    return m ? `${m[1]} MHz` : null;
  }
  if (field === "capacidade" && (categoria === "ssd" || categoria === "ssd_m2" || categoria === "armazenamento")) {
    const m = tl.match(/(\d+)\s*(gb|tb)\b/);
    return m ? `${m[1]}${m[2].toUpperCase()}` : null;
  }
  if (field === "vram_gb" && categoria === "placa_de_video") {
    const m = tl.match(/(\d+)\s*gb(?!\s*\/)/);
    if (!m) return null;
    const n = Number(m[1]);
    return n <= 48 ? String(n) : null;
  }
  if (field === "nucleos" && categoria === "processadores") {
    const core = tl.match(/(\d+)\s*[-]?\s*core/);
    if (core) return core[1];
    const nu = tl.match(/(\d+)\s*n[uú]cleos?/);
    return nu ? nu[1] : null;
  }
  if (field === "frequencia_ghz" && categoria === "processadores") {
    const m = tl.match(/(\d+[.,]\d+)\s*ghz/);
    return m ? `${m[1].replace(",", ".")} GHz` : null;
  }
  if (field === "tamanho_tela" && categoria === "monitores") {
    const m = tl.match(/(\d{2})\s*(?:['"]|pol|polegadas?)\b/);
    return m ? `${m[1]}"` : null;
  }
  if (field === "taxa_atualizacao" && categoria === "monitores") {
    const m = tl.match(/(\d{2,4})\s*hz\b/);
    return m ? `${m[1]} Hz` : null;
  }
  if (field === "resolucao" && categoria === "monitores") {
    const m = tl.match(/(\d{3,4})\s*[x×]\s*(\d{3,4})/);
    if (m) return `${m[1]}x${m[2]}`;
    if (/full hd|\bfhd\b/.test(tl)) return "1920x1080";
    if (/quad hd|\bqhd\b/.test(tl)) return "2560x1440";
    if (/\b4k\b|\buhd\b/.test(tl)) return "3840x2160";
    return null;
  }
  return null;
}

/** Pista de formato de teclado que a regra atual ainda não lê. */
function extraFormatoTeclado(nome: string): { id: string; nota: string } | null {
  const teclas = nome.match(/\b(\d{2,3})\s*(?:teclas?|keys?)\b/i);
  if (teclas) {
    const n = Number(teclas[1]);
    if (n < 60) {
      return { id: "titulo_teclas_poucas", nota: `título diz ${n} teclas` };
    }
    if (n <= 130) {
      return { id: "titulo_teclas", nota: `título diz ${n} teclas` };
    }
  }
  const layout = nome.match(/(?:^|[^0-9])(60|65|66|75|80|96)(?:[^0-9]|$)/);
  if (layout) return { id: "titulo_layout", nota: `título traz ${layout[1]} sem %` };
  return null;
}

const PROBLEM_COPY: Record<string, { title: string; detail: string; rank: number }> = {
  grupo_cor: {
    title: "Grupo juntou produtos diferentes pela cor",
    detail: "O código do grupo é cor ou “unissex”. O outro anúncio é outro modelo.",
    rank: 1,
  },
  copiar_modelo: {
    title: "Mesmo modelo já tem o campo em outro anúncio",
    detail: "O código do modelo bate. O valor está no outro anúncio e vale para os parecidos.",
    rank: 2,
  },
  regra_pronta: {
    title: "O título já casa com a regra e a ficha não tem o campo",
    detail: "A leitura do título cobriria o campo. A ficha gravada ficou sem ele.",
    rank: 3,
  },
  titulo_teclas: {
    title: "Título diz quantas teclas e o formato ficou vazio",
    detail: "A regra só lê 60%, TKL ou compacto. “87 teclas” e “104 keys” ficam de fora.",
    rank: 4,
  },
  titulo_teclas_poucas: {
    title: "Título tem poucas teclas",
    detail: "Menos de 60 teclas: keypad, controle ou instrumento, não um layout de teclado.",
    rank: 5,
  },
  titulo_layout: {
    title: "Título traz o layout sem o símbolo %",
    detail: "60, 65, 75, 80 ou 96 soltos no nome. A regra só reconhece quando vem com %.",
    rank: 6,
  },
};

function hitNota(hits: FichaFieldHit[]): string {
  return hits
    .map(
      (hit) =>
        `${labelSpec(hit.field)}: ${formatSpecValue(hit.value)} (${STORE_LABELS[hit.loja] || hit.loja})`
    )
    .join(" · ");
}

function ensureGroup(
  groups: Map<string, FichaVerifyGroup>,
  id: string,
  copy: { title: string; detail: string; rank: number }
): FichaVerifyGroup {
  let group = groups.get(id);
  if (!group) {
    group = { id, title: copy.title, detail: copy.detail, rank: copy.rank, total: 0, samples: [] };
    groups.set(id, group);
  }
  return group;
}

/** Separa o que não está em ficha 100% por problema parecido. */
export function computeFichaVerify(rows: FichaVerifyRow[]): FichaVerifyReport {
  const byGrupo = new Map<string, FichaVerifyRow[]>();
  for (const row of rows) {
    const grupo = row.grupo_produto;
    if (!grupo) continue;
    const list = byGrupo.get(grupo);
    if (list) list.push(row);
    else byGrupo.set(grupo, [row]);
  }

  const groups = new Map<string, FichaVerifyGroup>();
  let incompleteProducts = 0;
  let closableFromOtherStore = 0;

  for (const row of rows) {
    const categoria =
      normalizeCategoriaKey(row.categoria || row.categoria_display) || "?";
    const missing = missingFichaFields(categoria, row.especificacoes_padronizadas);
    if (!missing.length) continue;

    incompleteProducts += 1;
    const nome = row.nome_limpo || row.nome_original || "Produto";
    const siblings = row.grupo_produto ? byGrupo.get(row.grupo_produto) || [] : [];
    const weak = weakGrupo(row.grupo_produto);
    const falseHits: FichaFieldHit[] = [];
    const trueHits: FichaFieldHit[] = [];
    for (const field of missing) {
      const hits = hitsForField(row, siblings, field);
      if (!hits.length) continue;
      if (weak) falseHits.push(...hits);
      else trueHits.push(...hits);
    }
    const claimed = new Set<string>([
      ...falseHits.map((hit) => hit.field),
      ...trueHits.map((hit) => hit.field),
    ]);
    if (
      missing.every((field) => trueHits.some((hit) => hit.field === field)) &&
      falseHits.length === 0
    ) {
      closableFromOtherStore += 1;
    }

    const baseId = row.id || row.link || `${row.loja}|${nome}`;
    if (falseHits.length) {
      const group = ensureGroup(groups, "grupo_cor", PROBLEM_COPY.grupo_cor);
      group.total += 1;
      group.samples.push({
        id: `${baseId}|grupo_cor`,
        nome,
        loja: row.loja || "?",
        link: row.link,
        categoria,
        nota: hitNota(falseHits),
        hits: falseHits,
      });
    }
    if (trueHits.length) {
      const group = ensureGroup(groups, "copiar_modelo", PROBLEM_COPY.copiar_modelo);
      group.total += 1;
      group.samples.push({
        id: `${baseId}|copiar`,
        nome,
        loja: row.loja || "?",
        link: row.link,
        categoria,
        nota: hitNota(trueHits),
        hits: trueHits,
      });
    }

    for (const field of missing) {
      if (claimed.has(field)) continue;
      const suggested = suggestFromTitle(categoria, field, nome);
      if (suggested) {
        const group = ensureGroup(groups, "regra_pronta", PROBLEM_COPY.regra_pronta);
        group.total += 1;
        group.samples.push({
          id: `${baseId}|regra|${field}`,
          nome,
          loja: row.loja || "?",
          link: row.link,
          categoria,
          nota: `${labelSpec(field)} leria “${suggested}”`,
          hits: [],
        });
        continue;
      }
      if (categoria === "teclado" && field === "formato") {
        const extra = extraFormatoTeclado(nome);
        if (extra && PROBLEM_COPY[extra.id]) {
          const group = ensureGroup(groups, extra.id, PROBLEM_COPY[extra.id]);
          group.total += 1;
          group.samples.push({
            id: `${baseId}|${extra.id}`,
            nome,
            loja: row.loja || "?",
            link: row.link,
            categoria,
            nota: extra.nota,
            hits: [],
          });
          continue;
        }
      }
      const id = `sem_pista|${categoria}|${field}`;
      const group = ensureGroup(groups, id, {
        title: `Falta ${labelSpec(field).toLowerCase()} e não há pista`,
        detail: labelCategoria(categoria),
        rank: 7,
      });
      group.total += 1;
      group.samples.push({
        id: `${baseId}|${field}`,
        nome,
        loja: row.loja || "?",
        link: row.link,
        categoria,
        nota: "Conferir na página da loja.",
        hits: [],
      });
    }
  }

  const sorted = [...groups.values()].sort((a, b) => {
    if (a.rank !== b.rank) return a.rank - b.rank;
    if (b.total !== a.total) return b.total - a.total;
    return a.detail.localeCompare(b.detail, "pt-BR");
  });
  for (const group of sorted) {
    group.samples.sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
  }

  return { incompleteProducts, closableFromOtherStore, groups: sorted };
}
