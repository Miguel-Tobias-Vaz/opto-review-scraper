import type { Produto } from "../../lib/supabase";
import { money, timeAgo, STORE_LABELS } from "../../lib/format";

export function RecentActivity({
  rows,
  onSelect,
}: {
  rows: Produto[];
  onSelect: (row: Produto) => void;
}) {
  const recent = [...rows]
    .sort(
      (a, b) =>
        new Date(b.coletado_em || 0).getTime() -
        new Date(a.coletado_em || 0).getTime()
    )
    .slice(0, 8);

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
      <div className="flex items-center justify-between mb-6">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
          Coletados recentemente
        </h3>
      </div>
      {!recent.length && (
        <p className="text-sm text-gray-500 dark:text-gray-400">
          Nenhum produto no banco ainda — rode o scraper.
        </p>
      )}
      <div className="space-y-2">
        {recent.map((row) => (
          <button
            key={row.id}
            onClick={() => onSelect(row)}
            className="flex w-full items-center gap-4 p-3 rounded-lg hover:bg-gray-50 dark:hover:bg-neutral-900 transition-colors text-left"
          >
            {row.imagem_url ? (
              <img
                src={row.imagem_url}
                alt=""
                loading="lazy"
                className="h-10 w-10 rounded-lg object-contain bg-white"
                onError={(e) => {
                  (e.target as HTMLImageElement).style.visibility = "hidden";
                }}
              />
            ) : (
              <div className="h-10 w-10 rounded-lg bg-gray-100 dark:bg-neutral-900" />
            )}
            <div className="flex-1 min-w-0">
              <p className="text-sm font-medium text-gray-900 dark:text-gray-100 truncate">
                {row.nome_limpo || row.nome_original || "—"}
              </p>
              <p className="text-xs text-gray-500 dark:text-gray-400 truncate">
                {STORE_LABELS[row.loja] || row.loja} ·{" "}
                {row.categoria_display || row.categoria || "—"} ·{" "}
                {money(row.preco)}
              </p>
            </div>
            <div className="text-xs text-gray-400 dark:text-gray-500 shrink-0">
              {timeAgo(row.coletado_em)}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

export function CategoryBars({ rows }: { rows: Produto[] }) {
  const byCat: Record<string, number> = {};
  for (const row of rows) {
    const cat = row.categoria_display || row.categoria || "Outros";
    byCat[cat] = (byCat[cat] || 0) + 1;
  }
  const total = rows.length || 1;
  const entries = Object.entries(byCat).sort((a, b) => b[1] - a[1]);

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
      <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100 mb-4">
        Por categoria
      </h3>
      {!entries.length && (
        <p className="text-sm text-gray-500 dark:text-gray-400">Sem dados.</p>
      )}
      <div className="space-y-4">
        {entries.map(([cat, n]) => {
          const pct = Math.round((n / total) * 100);
          return (
            <div key={cat}>
              <div className="flex justify-between items-center mb-1">
                <span className="text-sm text-gray-600 dark:text-gray-400">
                  {cat}
                </span>
                <span className="text-sm font-medium text-gray-900 dark:text-gray-100">
                  {n} · {pct}%
                </span>
              </div>
              <div className="w-full bg-gray-200 dark:bg-neutral-800 rounded-full h-2">
                <div
                  className="bg-neutral-900 dark:bg-white h-2 rounded-full transition-all"
                  style={{ width: `${Math.max(pct, 2)}%` }}
                />
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
