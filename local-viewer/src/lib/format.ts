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
