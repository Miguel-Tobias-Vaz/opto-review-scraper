import { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, ExternalLink, Trash2, X } from "lucide-react";
import type { Produto } from "../../lib/supabase";
import { wipeProdutos } from "../../lib/supabase";
import {
  money,
  fmtDate,
  labelSpec,
  formatSpecValue,
  specsEntries,
  STORE_LABELS,
} from "../../lib/format";

const PAGE_SIZE = 50;

type SortKey =
  | "nome_limpo"
  | "loja"
  | "qtd_lojas"
  | "categoria_display"
  | "preco"
  | "coletado_em"
  | "marca";

const COLUMNS: { key: SortKey | null; label: string; title?: string }[] = [
  { key: null, label: "Img" },
  { key: "nome_limpo", label: "Produto" },
  { key: "loja", label: "Loja" },
  { key: "qtd_lojas", label: "# Lojas", title: "Em quantas lojas o mesmo produto aparece" },
  { key: "categoria_display", label: "Categoria" },
  { key: "preco", label: "Preço" },
  { key: null, label: "Specs", title: "Prévia das especificações técnicas" },
  { key: "coletado_em", label: "Coletado" },
  { key: "marca", label: "Marca" },
];

interface ProductsTableProps {
  rows: Produto[];
  loading: boolean;
  error: string | null;
  warning: string | null;
  selected: Produto | null;
  onSelect: (row: Produto | null) => void;
  onReload: () => void;
  multiStoreOnly?: boolean;
  onMultiStoreOnlyChange?: (value: boolean) => void;
}

export function ProductsTable({
  rows,
  loading,
  error,
  warning,
  selected,
  onSelect,
  onReload,
  multiStoreOnly = false,
  onMultiStoreOnlyChange,
}: ProductsTableProps) {
  const [search, setSearch] = useState("");
  const [filterLoja, setFilterLoja] = useState("");
  const [filterCat, setFilterCat] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>(
    multiStoreOnly ? "qtd_lojas" : "coletado_em"
  );
  const [sortAsc, setSortAsc] = useState(false);
  const [page, setPage] = useState(1);
  const [wiping, setWiping] = useState(false);
  const [wipeMsg, setWipeMsg] = useState<string | null>(null);

  useEffect(() => {
    if (multiStoreOnly) {
      setSortKey("qtd_lojas");
      setSortAsc(false);
    }
  }, [multiStoreOnly]);

  const lojas = useMemo(
    () => [...new Set(rows.map((r) => r.loja).filter(Boolean))].sort(),
    [rows]
  );
  const cats = useMemo(
    () =>
      [
        ...new Set(
          rows.map((r) => r.categoria_display || r.categoria).filter(Boolean)
        ),
      ].sort() as string[],
    [rows]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const result = rows.filter((row) => {
      if (multiStoreOnly && (row.qtd_lojas ?? 1) < 2) return false;
      if (filterLoja && row.loja !== filterLoja) return false;
      const catLabel = row.categoria_display || row.categoria || "";
      if (filterCat && catLabel !== filterCat) return false;
      if (!q) return true;
      const hay = [
        row.nome_limpo,
        row.nome_original,
        row.marca,
        row.modelo,
        row.loja,
        catLabel,
        ...specsEntries(row.especificacoes_padronizadas).flatMap(([k, v]) => [
          k,
          formatSpecValue(v),
        ]),
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });

    result.sort((a, b) => {
      let av: string | number;
      let bv: string | number;
      if (sortKey === "preco" || sortKey === "qtd_lojas") {
        av = Number(a[sortKey]) || 0;
        bv = Number(b[sortKey]) || 0;
      } else if (sortKey === "coletado_em") {
        av = a.coletado_em ? new Date(a.coletado_em).getTime() : 0;
        bv = b.coletado_em ? new Date(b.coletado_em).getTime() : 0;
      } else {
        av = (a[sortKey] ?? "").toString().toLowerCase();
        bv = (b[sortKey] ?? "").toString().toLowerCase();
      }
      if (av < bv) return sortAsc ? -1 : 1;
      if (av > bv) return sortAsc ? 1 : -1;
      return 0;
    });
    return result;
  }, [rows, search, filterLoja, filterCat, multiStoreOnly, sortKey, sortAsc]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  useEffect(() => {
    setPage(1);
  }, [search, filterLoja, filterCat, multiStoreOnly, sortKey, sortAsc]);
  useEffect(() => {
    if (page > pageCount) setPage(pageCount);
  }, [page, pageCount]);

  function toggleSort(key: SortKey) {
    if (sortKey === key) setSortAsc(!sortAsc);
    else {
      setSortKey(key);
      setSortAsc(key === "nome_limpo");
    }
  }

  async function wipeDatabase() {
    if (!rows.length) {
      setWipeMsg("A tabela produtos já está vazia.");
      return;
    }
    const ok = confirm(
      `Apagar TODOS os ${rows.length} produtos do Supabase?\n\nEsta ação NÃO pode ser desfeita.`
    );
    if (!ok) return;
    const typed = prompt("Digite APAGAR (maiúsculas) para confirmar:");
    if (typed !== "APAGAR") {
      setWipeMsg("Cancelado — confirmação incorreta.");
      return;
    }
    setWiping(true);
    setWipeMsg(null);
    const result = await wipeProdutos();
    setWiping(false);
    if (!result.ok) {
      setWipeMsg(result.message);
      return;
    }
    setWipeMsg(result.message);
    onSelect(null);
    onReload();
  }

  const pageStart = (page - 1) * PAGE_SIZE;
  const slice = filtered.slice(pageStart, pageStart + PAGE_SIZE);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <input
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Buscar por nome, marca, specs (DPI, socket…)…"
          className="flex-1 min-w-56 rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-3 py-2 text-sm text-gray-900 dark:text-gray-100 placeholder:text-gray-400 focus:outline-none focus:ring-2 focus:ring-white"
        />
        <select
          value={filterLoja}
          onChange={(e) => setFilterLoja(e.target.value)}
          className="rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
        >
          <option value="">Todas as lojas</option>
          {lojas.map((l) => (
            <option key={l} value={l}>
              {STORE_LABELS[l] || l}
            </option>
          ))}
        </select>
        <select
          value={filterCat}
          onChange={(e) => setFilterCat(e.target.value)}
          className="rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
        >
          <option value="">Todas categorias</option>
          {cats.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <button
          onClick={() => onMultiStoreOnlyChange?.(!multiStoreOnly)}
          title="Mostra só produtos encontrados em 2 ou mais lojas"
          className={`rounded-lg border px-3 py-2 text-sm transition-colors ${
            multiStoreOnly
              ? "border-white bg-neutral-100 dark:bg-neutral-900 text-neutral-900 dark:text-white"
              : "border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100"
          }`}
        >
          2+ lojas
        </button>
        <button
          onClick={() => {
            setSearch("");
            setFilterLoja("");
            setFilterCat("");
            onMultiStoreOnlyChange?.(false);
            onSelect(null);
          }}
          className="rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-3 py-2 text-sm text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100 transition-colors"
        >
          Limpar filtros
        </button>
        <button
          onClick={wipeDatabase}
          disabled={wiping}
          title="Apaga todos os produtos do Supabase"
          className="flex items-center gap-2 rounded-lg border border-neutral-500 dark:border-neutral-600 bg-neutral-100 dark:bg-neutral-900 px-3 py-2 text-sm text-neutral-700 dark:text-neutral-300 hover:bg-neutral-200 dark:hover:bg-neutral-800 transition-colors disabled:opacity-50"
        >
          <Trash2 className="h-4 w-4" />
          Limpar banco
        </button>
      </div>

      {(error || wipeMsg) && (
        <div className="rounded-lg border border-neutral-500 dark:border-neutral-600 bg-neutral-100 dark:bg-neutral-900 px-4 py-3 text-sm text-neutral-800 dark:text-neutral-200">
          {error || wipeMsg}
        </div>
      )}
      {warning && (
        <div className="rounded-lg border border-neutral-400 dark:border-neutral-700 bg-neutral-100 dark:bg-neutral-900 px-4 py-3 text-sm text-neutral-800 dark:text-neutral-200">
          {warning}
        </div>
      )}

      <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-gray-500 dark:text-gray-400">
        <p>
          {loading
            ? "Carregando produtos do Supabase…"
            : `${filtered.length} produto(s) — mostrando ${
                filtered.length ? pageStart + 1 : 0
              }–${Math.min(pageStart + PAGE_SIZE, filtered.length)}`}
        </p>
        {pageCount > 1 && (
          <div className="flex items-center gap-2">
            <button
              onClick={() => setPage((current) => Math.max(1, current - 1))}
              disabled={page === 1}
              className="rounded border border-gray-200 dark:border-neutral-800 p-1.5 disabled:opacity-40"
              title="Página anterior"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <span className="tabular-nums">
              Página {page} de {pageCount}
            </span>
            <button
              onClick={() => setPage((current) => Math.min(pageCount, current + 1))}
              disabled={page === pageCount}
              className="rounded border border-gray-200 dark:border-neutral-800 p-1.5 disabled:opacity-40"
              title="Próxima página"
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        )}
      </div>

      <div className={`grid gap-6 ${selected ? "lg:grid-cols-[1fr_380px]" : ""}`}>
        <div className="overflow-auto rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 shadow-sm">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-gray-200 dark:border-neutral-800 text-left">
                {COLUMNS.map((col) => (
                  <th
                    key={col.label}
                    title={col.title}
                    onClick={col.key ? () => toggleSort(col.key!) : undefined}
                    className={`px-3 py-3 font-medium text-gray-500 dark:text-gray-400 whitespace-nowrap ${
                      col.key ? "cursor-pointer select-none hover:text-gray-900 dark:hover:text-gray-100" : ""
                    }`}
                  >
                    {col.label}
                    {col.key === sortKey && (sortAsc ? " ↑" : " ↓")}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {!slice.length && (
                <tr>
                  <td
                    colSpan={COLUMNS.length}
                    className="px-3 py-8 text-center text-gray-500 dark:text-gray-400"
                  >
                    {loading ? "Carregando…" : "Nenhum produto encontrado."}
                  </td>
                </tr>
              )}
              {slice.map((row) => {
                const specs = specsEntries(row.especificacoes_padronizadas).slice(0, 4);
                const isSelected = selected?.id === row.id;
                return (
                  <tr
                    key={row.id}
                    onClick={() => onSelect(row)}
                    className={`border-b border-gray-100 dark:border-neutral-800/60 cursor-pointer transition-colors ${
                      isSelected
                        ? "bg-neutral-100 dark:bg-neutral-900"
                        : "hover:bg-gray-50 dark:hover:bg-neutral-900/60"
                    }`}
                  >
                    <td className="px-3 py-2">
                      {row.imagem_url ? (
                        <img
                          src={row.imagem_url}
                          alt=""
                          loading="lazy"
                          className="h-10 w-10 rounded object-contain bg-white"
                          onError={(e) => {
                            (e.target as HTMLImageElement).style.display = "none";
                          }}
                        />
                      ) : (
                        "—"
                      )}
                    </td>
                    <td className="px-3 py-2 max-w-72 text-gray-900 dark:text-gray-100">
                      {row.nome_limpo || row.nome_original || "—"}
                    </td>
                    <td className="px-3 py-2">
                      <Badge>{STORE_LABELS[row.loja] || row.loja}</Badge>
                    </td>
                    <td className="px-3 py-2 text-center">
                      <span
                        title={row.lojas_lista || "Só nesta loja"}
                        className={`inline-flex h-6 w-6 items-center justify-center rounded-full text-xs font-medium ${
                          (row.qtd_lojas ?? 1) >= 2
                            ? "bg-neutral-900 text-white dark:bg-white dark:text-black"
                            : "bg-gray-100 dark:bg-neutral-900 text-gray-600 dark:text-gray-400"
                        }`}
                      >
                        {row.qtd_lojas ?? 1}
                      </span>
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap text-gray-600 dark:text-gray-400">
                      {row.categoria_display || row.categoria || "—"}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap">
                      <div className="font-semibold text-gray-900 dark:text-gray-100">
                        {money(row.preco)}
                      </div>
                      {row.preco_sem_desconto != null && (
                        <div className="text-xs text-gray-400 line-through">
                          {money(row.preco_sem_desconto)}
                        </div>
                      )}
                      {row.tem_desconto && (
                        <span className="text-xs font-medium text-neutral-400">
                          -{row.desconto_percentual ?? "?"}%
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2 max-w-64">
                      {specs.length ? (
                        <div className="flex flex-wrap gap-1">
                          {specs.map(([k, v]) => (
                            <span
                              key={k}
                              title={`${labelSpec(k)}: ${formatSpecValue(v)}`}
                              className="rounded bg-gray-100 dark:bg-neutral-900 px-1.5 py-0.5 text-xs text-gray-600 dark:text-gray-400"
                            >
                              {labelSpec(k)}:{" "}
                              <strong className="text-gray-900 dark:text-gray-200">
                                {formatSpecValue(v)}
                              </strong>
                            </span>
                          ))}
                        </div>
                      ) : (
                        <span className="text-xs text-gray-400">Sem specs</span>
                      )}
                    </td>
                    <td className="px-3 py-2 whitespace-nowrap text-xs text-gray-500 dark:text-gray-400">
                      {fmtDate(row.coletado_em)}
                    </td>
                    <td className="px-3 py-2 text-gray-600 dark:text-gray-400">
                      {row.marca || "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        {selected && (
          <ProductDetail row={selected} onClose={() => onSelect(null)} />
        )}
      </div>
    </div>
  );
}

function Badge({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-full bg-gray-100 dark:bg-neutral-900 px-2.5 py-0.5 text-xs font-medium text-gray-600 dark:text-gray-300">
      {children}
    </span>
  );
}

export function ProductDetail({
  row,
  onClose,
}: {
  row: Produto;
  onClose: () => void;
}) {
  const specs = row.especificacoes_padronizadas || {};
  const entries = specsEntries(specs);

  return (
    <aside className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-5 shadow-sm h-fit sticky top-6">
      <div className="flex items-start justify-between gap-2 mb-3">
        <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">
          {row.nome_limpo || row.nome_original}
        </h2>
        <button
          onClick={onClose}
          className="shrink-0 rounded p-1 text-gray-400 hover:text-gray-900 dark:hover:text-gray-100 transition-colors"
        >
          <X className="h-4 w-4" />
        </button>
      </div>
      {row.imagem_url && (
        <img
          src={row.imagem_url}
          alt=""
          className="mb-3 h-36 w-full rounded-lg object-contain bg-white"
          onError={(e) => {
            (e.target as HTMLImageElement).style.display = "none";
          }}
        />
      )}
      <p className="text-xs text-gray-500 dark:text-gray-400 mb-3">
        {STORE_LABELS[row.loja] || row.loja} ·{" "}
        {row.categoria_display || row.categoria || "—"}
        <br />
        Coletado: {fmtDate(row.coletado_em)}
      </p>
      <p className="text-sm text-gray-900 dark:text-gray-100 mb-1">
        <strong>Preço:</strong> {money(row.preco)}{" "}
        {row.preco_sem_desconto != null && (
          <span className="text-gray-400 line-through">
            (de {money(row.preco_sem_desconto)})
          </span>
        )}
      </p>
      <p className="text-sm text-gray-600 dark:text-gray-400 mb-1">
        <strong>Disponível em:</strong> {row.qtd_lojas ?? 1} loja(s) —{" "}
        {row.lojas_lista || row.loja || "—"}
      </p>
      <p className="text-sm text-gray-600 dark:text-gray-400 mb-3">
        <strong>Marca / modelo:</strong> {row.marca || "—"} / {row.modelo || "—"}
      </p>
      {row.link && (
        <a
          href={row.link}
          target="_blank"
          rel="noopener"
          className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-neutral-900 dark:text-white hover:underline"
        >
          Abrir na loja <ExternalLink className="h-3.5 w-3.5" />
        </a>
      )}
      <h3 className="mt-2 mb-2 text-sm font-semibold text-gray-900 dark:text-gray-100">
        Especificações técnicas{" "}
        <span className="rounded-full bg-gray-100 dark:bg-neutral-900 px-2 py-0.5 text-xs text-gray-600 dark:text-gray-300">
          {entries.length}
        </span>
      </h3>
      {!entries.length && (
        <p className="text-xs text-gray-500 dark:text-gray-400">
          Nenhuma especificação técnica salva neste produto.
        </p>
      )}
      {entries.length > 0 && (
        <>
          <table className="w-full text-xs">
            <tbody>
              {entries.map(([k, v]) => (
                <tr
                  key={k}
                  className="border-b border-gray-100 dark:border-neutral-800/60"
                >
                  <th className="py-1.5 pr-2 text-left font-medium text-gray-500 dark:text-gray-400 align-top">
                    {labelSpec(k)}
                  </th>
                  <td className="py-1.5 text-gray-900 dark:text-gray-100">
                    {formatSpecValue(v)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <details className="mt-3">
            <summary className="cursor-pointer text-xs text-gray-500 dark:text-gray-400">
              Ver JSON bruto
            </summary>
            <pre className="mt-2 max-h-64 overflow-auto rounded-lg bg-gray-50 dark:bg-black p-3 text-xs text-gray-700 dark:text-gray-300">
              {JSON.stringify(specs, null, 2)}
            </pre>
          </details>
        </>
      )}
    </aside>
  );
}
