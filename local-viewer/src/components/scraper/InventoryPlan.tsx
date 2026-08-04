import { ClipboardList, AlertTriangle, Layers } from "lucide-react";
import type { StoreInventory } from "../../lib/scraperApi";
import { STORE_LABELS, duracao, fmtDate, labelCategoria, num } from "../../lib/format";

interface InventoryPlanProps {
  inventory: Record<string, StoreInventory>;
  compact?: boolean;
}

function totals(inventory: Record<string, StoreInventory>) {
  const stores = Object.values(inventory);
  const itens = stores.reduce((acc, s) => acc + (s.total_itens || 0), 0);
  const esgotados = stores.reduce((acc, s) => acc + (s.total_esgotados || 0), 0);
  const categorias = stores.reduce(
    (acc, s) => acc + Object.keys(s.categorias || {}).length,
    0
  );
  const paginas = stores.reduce((acc, s) => acc + (s.total_paginas || 0), 0);
  return { itens, esgotados, categorias, paginas, lojas: stores.length };
}

export function InventoryPlan({ inventory, compact = false }: InventoryPlanProps) {
  const stores = Object.keys(inventory);

  if (stores.length === 0) {
    return (
      <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
        <h3 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-gray-100">
          <ClipboardList className="h-4 w-4" /> Plano de coleta
        </h3>
        <p className="mt-2 text-sm text-gray-600 dark:text-gray-400">
          Nenhum inventário ainda. Rode o modo{" "}
          <span className="font-semibold text-neutral-900 dark:text-white">
            Inventário
          </span>{" "}
          para descobrir quantos produtos cada loja tem — leva cerca de 1 minuto
          por loja e não abre páginas de produto.
        </p>
      </div>
    );
  }

  const t = totals(inventory);

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
      <div className="flex items-start justify-between gap-4">
        <h3 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-gray-100">
          <ClipboardList className="h-4 w-4" /> Plano de coleta
        </h3>
        <p className="text-right text-sm text-gray-600 dark:text-gray-400">
          <span className="text-2xl font-bold text-neutral-900 dark:text-white">
            {num(t.itens)}
          </span>{" "}
          disponíveis
          <br />
          {t.categorias} categorias em {t.lojas} loja(s)
          {t.esgotados > 0 && (
            <>
              <br />
              <span className="text-xs text-neutral-500">
                {num(t.esgotados)} esgotados ignorados
              </span>
            </>
          )}
        </p>
      </div>

      <div
        className={`mt-5 grid gap-5 ${
          compact ? "" : "md:grid-cols-2 xl:grid-cols-3"
        }`}
      >
        {stores.map((store) => {
          const inv = inventory[store];
          const cats = Object.entries(inv.categorias || {}).sort(
            (a, b) => (b[1].itens || 0) - (a[1].itens || 0)
          );
          const maior = Math.max(1, ...cats.map(([, c]) => c.itens || 0));

          return (
            <div key={store}>
              <div className="mb-2 flex items-center justify-between gap-2">
                <span className="flex items-center gap-2 text-sm font-semibold text-gray-900 dark:text-gray-100">
                  {STORE_LABELS[store] || store}
                  {inv.modo === "scanner" && (
                    <span className="rounded bg-neutral-100 dark:bg-neutral-900 px-1.5 py-0.5 text-xs font-medium text-neutral-900 dark:text-white">
                      scanner
                    </span>
                  )}
                  {!inv.concluido && (
                    <span className="rounded bg-neutral-100 dark:bg-neutral-900 px-1.5 py-0.5 text-xs font-medium text-neutral-800 dark:text-neutral-200">
                      parcial
                    </span>
                  )}
                </span>
                <span className="text-sm font-medium text-gray-700 dark:text-gray-300">
                  {num(inv.total_itens)} disponíveis
                  {inv.total_esgotados > 0 && (
                    <span className="ml-1 text-xs font-normal text-neutral-500">
                      · {num(inv.total_esgotados)} esgotados
                    </span>
                  )}
                </span>
              </div>

              <div className="space-y-1.5">
                {cats.map(([cat, info]) => (
                  <div key={cat}>
                    <div className="flex items-center justify-between text-xs text-gray-600 dark:text-gray-400">
                      <span className="flex items-center gap-1.5">
                        {labelCategoria(cat)}
                        {info.erro && (
                          <span title={info.erro}>
                            <AlertTriangle className="h-3 w-3 text-neutral-400" />
                          </span>
                        )}
                      </span>
                      <span className="tabular-nums">
                        {num(info.itens)}
                        {(info.esgotados || 0) > 0 && (
                          <span className="text-neutral-500">
                            {" "}
                            · {num(info.esgotados)} esg
                          </span>
                        )}
                        {info.paginas > 1 && (
                          <span className="text-gray-400 dark:text-gray-500">
                            {" "}
                            · {info.paginas} pág
                          </span>
                        )}
                      </span>
                    </div>
                    <div className="mt-0.5 h-1.5 w-full overflow-hidden rounded-full bg-gray-200 dark:bg-neutral-900">
                      <div
                        className="h-1.5 rounded-full bg-white"
                        style={{ width: `${((info.itens || 0) / maior) * 100}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <p className="mt-2 text-xs text-gray-400 dark:text-gray-500">
                {fmtDate(inv.gerado_em)}
                {inv.duracao_seg != null && ` · ${duracao(inv.duracao_seg)}`}
              </p>
            </div>
          );
        })}
      </div>
    </div>
  );
}

/** Cobertura de dados por loja — preenchido pelo modo scanner. */
export function ScannerCoverage({
  inventory,
}: {
  inventory: Record<string, StoreInventory>;
}) {
  const stores = Object.entries(inventory).filter(([, inv]) =>
    Object.values(inv.categorias || {}).some((c) => c.specs || c.campos)
  );

  if (stores.length === 0) return null;

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
      <h3 className="flex items-center gap-2 text-lg font-semibold text-gray-900 dark:text-gray-100">
        <Layers className="h-4 w-4" /> Cobertura de dados por loja
      </h3>
      <p className="mt-1 text-sm text-gray-600 dark:text-gray-400">
        Quantos campos cada loja entrega. Vitrine = % dos cards com o campo
        preenchido; specs = média de especificações por produto na amostra de
        páginas de produto.
      </p>

      <div className="mt-4 space-y-6">
        {stores.map(([store, inv]) => {
          const cats = Object.entries(inv.categorias || {});
          return (
            <div key={store}>
              <h4 className="mb-2 text-sm font-semibold text-gray-900 dark:text-gray-100">
                {STORE_LABELS[store] || store}
              </h4>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-gray-500 dark:text-gray-400">
                    <tr>
                      <th className="pb-2 pr-4 font-medium">Categoria</th>
                      <th className="pb-2 pr-4 font-medium">Itens</th>
                      <th className="pb-2 pr-4 font-medium">Nome</th>
                      <th className="pb-2 pr-4 font-medium">Preço</th>
                      <th className="pb-2 pr-4 font-medium">Preço antigo</th>
                      <th className="pb-2 pr-4 font-medium">Imagem</th>
                      <th className="pb-2 font-medium">Specs (média)</th>
                    </tr>
                  </thead>
                  <tbody className="text-gray-700 dark:text-gray-300">
                    {cats.map(([cat, info]) => {
                      const base = Math.max(1, info.itens_contados || info.itens || 0);
                      const pct = (v?: number) =>
                        v == null ? "—" : `${Math.round((v / base) * 100)}%`;
                      return (
                        <tr
                          key={cat}
                          className="border-t border-gray-100 dark:border-neutral-800"
                        >
                          <td className="py-1.5 pr-4">{labelCategoria(cat)}</td>
                          <td className="py-1.5 pr-4 tabular-nums">
                            {num(info.itens_contados || info.itens)}
                          </td>
                          <td className="py-1.5 pr-4">{pct(info.campos?.nome)}</td>
                          <td className="py-1.5 pr-4">{pct(info.campos?.preco)}</td>
                          <td className="py-1.5 pr-4">
                            {pct(info.campos?.preco_sem_desconto)}
                          </td>
                          <td className="py-1.5 pr-4">
                            {pct(info.campos?.imagem_url)}
                          </td>
                          <td className="py-1.5 tabular-nums">
                            {info.specs?.amostras
                              ? `${info.specs.media_campos} campos`
                              : "—"}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
