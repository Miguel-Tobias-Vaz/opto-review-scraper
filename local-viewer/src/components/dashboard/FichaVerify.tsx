import { useEffect, useMemo, useState } from "react";
import { ExternalLink } from "lucide-react";
import type { Produto } from "../../lib/supabase";
import {
  STORE_LABELS,
  computeFichaVerify,
  labelCategoria,
  num,
} from "../../lib/format";

const PAGE = 8;

function categoryLabel(cat: string, categories: string[]): string {
  const label = labelCategoria(cat);
  const shared = categories.filter((item) => labelCategoria(item) === label).length > 1;
  return shared ? `${label} (${cat})` : label;
}

export function FichaVerify({
  rows,
  initialCategory = null,
}: {
  rows: Produto[];
  initialCategory?: string | null;
}) {
  const report = useMemo(() => computeFichaVerify(rows), [rows]);
  const [category, setCategory] = useState(initialCategory || "");
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [visible, setVisible] = useState(PAGE);

  useEffect(() => {
    setCategory(initialCategory || "");
  }, [initialCategory]);

  useEffect(() => {
    setVisible(PAGE);
  }, [openKey, category]);

  const categories = useMemo(() => {
    const keys = [
      ...new Set(report.groups.flatMap((group) => group.samples.map((sample) => sample.categoria))),
    ];
    return keys.sort((a, b) => labelCategoria(a).localeCompare(labelCategoria(b), "pt-BR"));
  }, [report.groups]);

  const groups = report.groups
    .map((group) => {
      const samples = category
        ? group.samples.filter((sample) => sample.categoria === category)
        : group.samples;
      return { ...group, samples, total: samples.length };
    })
    .filter((group) => group.total > 0);

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 p-6 shadow-sm">
        <h3 className="text-lg font-semibold text-gray-900 dark:text-gray-100">
          Verificar ficha
        </h3>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-1 max-w-3xl">
          Separado pelo problema, não pela categoria. Itens com a mesma falha
          ficam juntos — o que vale para um vale para os parecidos.
        </p>
        <div className="mt-4 flex flex-wrap gap-6">
          <Stat label="Sem ficha 100%" value={num(report.incompleteProducts)} />
          <Stat
            label="Fecham no mesmo modelo"
            value={num(report.closableFromOtherStore)}
          />
          <Stat label="Problemas" value={num(groups.length)} />
        </div>
      </div>

      <select
        value={category}
        onChange={(e) => {
          setCategory(e.target.value);
          setOpenKey(null);
        }}
        className="rounded-lg border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-3 py-2 text-sm text-gray-900 dark:text-gray-100"
      >
        <option value="">Todas as categorias</option>
        {categories.map((cat) => (
          <option key={cat} value={cat}>
            {categoryLabel(cat, categories)}
          </option>
        ))}
      </select>

      {!groups.length && (
        <p className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 px-6 py-8 text-sm text-gray-500 dark:text-gray-400">
          {report.incompleteProducts
            ? "Nenhum problema nesse filtro."
            : "Nenhuma exceção. Todas as fichas carregadas estão em 100%."}
        </p>
      )}

      <div className="space-y-3">
        {groups.map((group) => {
          const open = openKey === group.id;
          const shown = group.samples.slice(0, visible);
          return (
            <section
              key={group.id}
              className="rounded-xl border border-gray-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 shadow-sm"
            >
              <button
                type="button"
                onClick={() => setOpenKey(open ? null : group.id)}
                className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left"
              >
                <div>
                  <p className="font-medium text-gray-900 dark:text-gray-100">{group.title}</p>
                  <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
                    {`${group.detail} · ${num(group.total)} ${group.total === 1 ? "produto" : "produtos"}`}
                  </p>
                </div>
                <span className="text-xs text-gray-400">{open ? "Fechar" : "Abrir"}</span>
              </button>

              {open && (
                <ul className="border-t border-gray-100 dark:border-neutral-800">
                  {shown.map((sample) => (
                    <li
                      key={sample.id}
                      className="px-5 py-3 border-b border-gray-100 dark:border-neutral-800/70 last:border-b-0"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="text-sm text-gray-900 dark:text-gray-100">{sample.nome}</p>
                          <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                            {`${STORE_LABELS[sample.loja] || sample.loja} · ${labelCategoria(sample.categoria)}`}
                          </p>
                          <p className="text-xs text-gray-600 dark:text-gray-300 mt-1">{sample.nota}</p>
                        </div>
                        {sample.link && (
                          <a
                            href={sample.link}
                            target="_blank"
                            rel="noopener"
                            className="inline-flex items-center gap-1 text-xs font-medium text-neutral-900 dark:text-white hover:underline shrink-0"
                          >
                            Abrir na loja <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                      </div>
                      {sample.hits.length > 0 && (
                        <ul className="mt-2 space-y-1">
                          {sample.hits.map((hit) => (
                            <li
                              key={`${hit.field}|${hit.loja}|${hit.link || hit.nome}`}
                              className="text-xs text-gray-500 dark:text-gray-400"
                            >
                              {hit.nome}
                              {hit.link && (
                                <>
                                  {" "}
                                  <a
                                    href={hit.link}
                                    target="_blank"
                                    rel="noopener"
                                    className="underline"
                                  >
                                    ver
                                  </a>
                                </>
                              )}
                            </li>
                          ))}
                        </ul>
                      )}
                    </li>
                  ))}
                  {group.samples.length > shown.length && (
                    <li className="px-5 py-3">
                      <button
                        type="button"
                        onClick={() => setVisible((n) => n + PAGE)}
                        className="text-sm font-medium text-gray-700 dark:text-gray-200 hover:underline"
                      >
                        {`Mostrar mais (${num(group.samples.length - shown.length)})`}
                      </button>
                    </li>
                  )}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-2xl font-bold tabular-nums text-neutral-900 dark:text-white">
        {value}
      </p>
      <p className="text-xs text-gray-500 dark:text-gray-400">{label}</p>
    </div>
  );
}
