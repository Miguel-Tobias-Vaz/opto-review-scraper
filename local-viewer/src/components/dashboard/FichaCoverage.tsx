import type { Produto } from "../../lib/supabase";
import {
  STORE_LABELS,
  computeFichaCoverage,
  labelCategoria,
  num,
  pct,
} from "../../lib/format";

const STORES = ["kabum", "pichau", "terabyte"] as const;

export function FichaCoverage({
  rows,
  compact = false,
  onVerify,
}: {
  rows: Produto[];
  compact?: boolean;
  onVerify?: (categoria?: string) => void;
}) {
  const cov = computeFichaCoverage(rows);
  const cats = Object.entries(cov.byCategory).sort((a, b) => b[1].total - a[1].total);

  return (
    <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
      <div className="flex items-start justify-between gap-4 mb-4">
        <div>
          <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
            Ficha 100%
          </h3>
          <p className="text-sm text-gray-500 dark:text-gray-400 mt-1">
            Todos os campos de comparação preenchidos — sem chute.
          </p>
        </div>
        <div className="text-right shrink-0">
          <p>
            <span className="text-2xl font-bold tabular-nums text-neutral-900 dark:text-white">
              {num(cov.complete)}
            </span>
            <span className="text-sm text-gray-500 dark:text-gray-400">
              {" "}
              / {num(cov.total)} · {pct(cov.complete, cov.total)}
            </span>
          </p>
          {onVerify && cov.total > cov.complete && (
            <button
              type="button"
              onClick={() => onVerify()}
              className="mt-1 text-sm font-medium text-neutral-900 dark:text-white hover:underline"
            >
              Verificar {num(cov.total - cov.complete)}
            </button>
          )}
        </div>
      </div>

      <div className="flex flex-wrap gap-3 mb-4">
        {STORES.map((store) => {
          const cell = cov.byStore[store];
          if (!cell) return null;
          return (
            <p key={store} className="text-sm text-gray-600 dark:text-gray-400">
              <span className="font-medium text-gray-900 dark:text-gray-100">
                {STORE_LABELS[store] || store}
              </span>{" "}
              {num(cell.complete)}/{num(cell.total)} ({pct(cell.complete, cell.total)})
            </p>
          );
        })}
      </div>

      {!compact && cats.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-xs text-gray-500 dark:text-gray-400">
                <th className="pb-2 font-medium">Categoria</th>
                <th className="pb-2 font-medium text-right">Total</th>
                <th className="pb-2 font-medium text-right">Verificar</th>
                {STORES.map((store) => (
                  <th key={store} className="pb-2 font-medium text-right">
                    {STORE_LABELS[store]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {cats.map(([cat, cell]) => (
                <tr
                  key={cat}
                  className="border-t border-gray-100 dark:border-neutral-800"
                >
                  <td className="py-2 text-gray-800 dark:text-gray-200">
                    {labelCategoria(cat)}
                  </td>
                  <td className="py-2 text-right tabular-nums text-gray-700 dark:text-gray-300">
                    {num(cell.complete)}/{num(cell.total)}{" "}
                    <span className="text-gray-400">{pct(cell.complete, cell.total)}</span>
                  </td>
                  <td className="py-2 text-right tabular-nums">
                    {cell.total > cell.complete ? (
                      <button
                        type="button"
                        onClick={() => onVerify?.(cat)}
                        aria-label={`Verificar ${labelCategoria(cat)}`}
                        className="font-medium text-neutral-900 dark:text-white hover:underline disabled:no-underline disabled:text-gray-400"
                        disabled={!onVerify}
                      >
                        {num(cell.total - cell.complete)}
                      </button>
                    ) : (
                      <span className="text-gray-400">—</span>
                    )}
                  </td>
                  {STORES.map((store) => {
                    const s = cell.byStore[store];
                    return (
                      <td
                        key={store}
                        className="py-2 text-right tabular-nums text-gray-500 dark:text-gray-400"
                      >
                        {s
                          ? `${num(s.complete)}/${num(s.total)}`
                          : "—"}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
