import { Store } from "lucide-react";
import type { Produto } from "../../lib/supabase";
import { money, STORE_LABELS } from "../../lib/format";

interface MultiStoreMatchesProps {
  rows: Produto[];
  onOpen: () => void;
  onSelect: (row: Produto) => void;
}

interface MatchGroup {
  key: string;
  nome: string;
  imagem?: string;
  categoria?: string;
  marca?: string;
  ofertas: Produto[];
  minPreco: number | null;
  maxPreco: number | null;
}

function buildGroups(rows: Produto[]): MatchGroup[] {
  const byGrupo = new Map<string, Produto[]>();

  for (const row of rows) {
    if ((row.qtd_lojas ?? 1) < 2) continue;
    const key = row.grupo_produto;
    if (!key) continue;
    if (!byGrupo.has(key)) byGrupo.set(key, []);
    byGrupo.get(key)!.push(row);
  }

  const groups: MatchGroup[] = [];
  for (const [key, ofertas] of byGrupo) {
    const lojas = new Set(ofertas.map((o) => o.loja).filter(Boolean));
    if (lojas.size < 2) continue;

    const precos = ofertas
      .map((o) => Number(o.preco))
      .filter((n) => Number.isFinite(n) && n > 0);
    const amostra = ofertas[0];
    groups.push({
      key,
      nome: amostra.nome_limpo || amostra.nome_original || "Produto",
      imagem: amostra.imagem_url,
      categoria: amostra.categoria_display || amostra.categoria,
      marca: amostra.marca,
      ofertas: [...ofertas].sort(
        (a, b) => (Number(a.preco) || Infinity) - (Number(b.preco) || Infinity)
      ),
      minPreco: precos.length ? Math.min(...precos) : null,
      maxPreco: precos.length ? Math.max(...precos) : null,
    });
  }

  return groups.sort((a, b) => {
    if (b.ofertas.length !== a.ofertas.length) {
      return b.ofertas.length - a.ofertas.length;
    }
    return (a.minPreco ?? Infinity) - (b.minPreco ?? Infinity);
  });
}

export function countMultiStoreGroups(rows: Produto[]): number {
  return buildGroups(rows).length;
}

export function MultiStoreMatches({
  rows,
  onOpen,
  onSelect,
}: MultiStoreMatchesProps) {
  const groups = buildGroups(rows);
  const preview = groups.slice(0, 12);

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-6">
        <div>
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Em 2 ou mais lojas
          </h3>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
            {groups.length
              ? `${groups.length} produto(s) encontrados em mais de uma loja`
              : "Nenhum match entre lojas ainda"}
          </p>
        </div>
        {groups.length > 0 && (
          <button
            onClick={onOpen}
            className="text-sm font-medium text-neutral-900 dark:text-white hover:underline"
          >
            Ver todos na lista
          </button>
        )}
      </div>

      {!preview.length && (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          Colete Kabum, Pichau e Terabyte para comparar o mesmo item entre lojas.
        </p>
      )}

      <div className="space-y-3">
        {preview.map((group) => {
          const economia =
            group.minPreco != null &&
            group.maxPreco != null &&
            group.maxPreco > group.minPreco
              ? group.maxPreco - group.minPreco
              : null;

          return (
            <button
              key={group.key}
              onClick={() => onSelect(group.ofertas[0])}
              className="flex w-full items-start gap-4 p-3 rounded-lg hover:bg-gray-50 dark:hover:bg-neutral-900 transition-colors text-left"
            >
              {group.imagem ? (
                <img
                  src={group.imagem}
                  alt=""
                  loading="lazy"
                  className="h-12 w-12 rounded-lg object-contain bg-white shrink-0"
                  onError={(e) => {
                    (e.target as HTMLImageElement).style.visibility = "hidden";
                  }}
                />
              ) : (
                <div className="h-12 w-12 rounded-lg bg-gray-100 dark:bg-neutral-900 shrink-0 grid place-content-center">
                  <Store className="h-4 w-4 text-gray-400" />
                </div>
              )}

              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium text-gray-900 dark:text-gray-100 truncate">
                  {group.nome}
                </p>
                <p className="text-xs text-gray-500 dark:text-gray-400 truncate">
                  {[group.marca, group.categoria].filter(Boolean).join(" · ") ||
                    "—"}
                </p>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {group.ofertas.map((oferta) => (
                    <span
                      key={oferta.id}
                      className="inline-flex items-center gap-1 rounded-full bg-neutral-100 dark:bg-neutral-900 px-2 py-0.5 text-xs text-neutral-900 dark:text-white"
                    >
                      {STORE_LABELS[oferta.loja] || oferta.loja}
                      <strong className="font-semibold">
                        {money(oferta.preco)}
                      </strong>
                    </span>
                  ))}
                </div>
              </div>

              <div className="text-right shrink-0">
                <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">
                  {money(group.minPreco)}
                </p>
                {economia != null && (
                  <p className="text-xs text-neutral-700 dark:text-neutral-300">
                    até {money(economia)} a menos
                  </p>
                )}
                <p className="text-xs text-gray-400 mt-0.5">
                  {group.ofertas.length} ofertas
                </p>
              </div>
            </button>
          );
        })}
      </div>

      {groups.length > preview.length && (
        <button
          onClick={onOpen}
          className="mt-4 w-full rounded-lg border border-gray-200 dark:border-neutral-800 py-2 text-sm text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-100 transition-colors"
        >
          +{groups.length - preview.length} produto(s) — abrir lista filtrada
        </button>
      )}
    </div>
  );
}
