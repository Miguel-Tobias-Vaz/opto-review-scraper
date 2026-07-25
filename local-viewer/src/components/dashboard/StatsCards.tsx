import { Package, Tag, Store, ClipboardList, TrendingUp, GitCompare } from "lucide-react";
import type { Produto } from "../../lib/supabase";
import type { StoreInventory } from "../../lib/scraperApi";
import { STORE_LABELS, num } from "../../lib/format";
import { countMultiStoreGroups } from "./MultiStoreMatches";

const CARD_COLORS = [
  { bg: "bg-accent-50 dark:bg-accent-900/20", fg: "text-accent-600 dark:text-accent-400" },
  { bg: "bg-amber-50 dark:bg-amber-900/20", fg: "text-amber-600 dark:text-amber-400" },
  { bg: "bg-emerald-50 dark:bg-emerald-900/20", fg: "text-emerald-600 dark:text-emerald-400" },
  { bg: "bg-sky-50 dark:bg-sky-900/20", fg: "text-sky-600 dark:text-sky-400" },
  { bg: "bg-rose-50 dark:bg-rose-900/20", fg: "text-rose-600 dark:text-rose-400" },
];

interface StatsCardsProps {
  rows: Produto[];
  plan?: Record<string, StoreInventory>;
  onMultiStoreClick?: () => void;
}

export function StatsCards({ rows, plan, onMultiStoreClick }: StatsCardsProps) {
  const byLoja: Record<string, number> = {};
  let comDesconto = 0;
  for (const row of rows) {
    byLoja[row.loja] = (byLoja[row.loja] || 0) + 1;
    if (row.tem_desconto) comDesconto += 1;
  }
  const multiStore = countMultiStoreGroups(rows);

  const planStores = Object.values(plan ?? {});
  const planTotal = planStores.reduce((acc, s) => acc + (s.total_itens || 0), 0);
  const planCategorias = planStores.reduce(
    (acc, s) => acc + Object.keys(s.categorias || {}).length,
    0
  );

  const cobertura = (coletado: number, planejado?: number) =>
    planejado ? `${Math.round((coletado / planejado) * 100)}% do catálogo` : null;

  const cards: {
    label: string;
    value: string;
    hint?: string | null;
    icon: typeof Package;
    onClick?: () => void;
  }[] = [
    {
      label: "Produtos coletados",
      value: num(rows.length),
      hint: planTotal
        ? `de ${num(planTotal)} — ${cobertura(rows.length, planTotal)}`
        : null,
      icon: Package,
    },
    {
      label: "Em 2+ lojas",
      value: num(multiStore),
      hint: multiStore
        ? "mesmo produto em Kabum, Pichau ou Terabyte"
        : "nenhum match entre lojas",
      icon: GitCompare,
      onClick: onMultiStoreClick,
    },
  ];

  if (planTotal) {
    cards.push({
      label: "Plano de coleta",
      value: `${num(planTotal)} produtos`,
      hint: `${planCategorias} categorias em ${planStores.length} loja(s)`,
      icon: ClipboardList,
    });
  }

  cards.push({
    label: "Com desconto",
    value: num(comDesconto),
    hint: rows.length
      ? `${Math.round((comDesconto / rows.length) * 100)}% dos coletados`
      : null,
    icon: Tag,
  });

  for (const [loja, n] of Object.entries(byLoja).sort()) {
    const planejado = plan?.[loja]?.total_itens;
    cards.push({
      label: STORE_LABELS[loja] || loja,
      value: num(n),
      hint: planejado ? `de ${num(planejado)} — ${cobertura(n, planejado)}` : null,
      icon: Store,
    });
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6 mb-8">
      {cards.map((card, i) => {
        const color = CARD_COLORS[i % CARD_COLORS.length];
        const Icon = card.icon;
        const interactive = Boolean(card.onClick);
        const TagName = interactive ? "button" : "div";
        return (
          <TagName
            key={card.label}
            type={interactive ? "button" : undefined}
            onClick={card.onClick}
            className={`p-6 rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 shadow-sm hover:shadow-md transition-shadow text-left ${
              interactive ? "cursor-pointer focus:outline-none focus:ring-2 focus:ring-accent-500" : ""
            }`}
          >
            <div className="flex items-center justify-between mb-4">
              <div className={`p-2 rounded-lg ${color.bg}`}>
                <Icon className={`h-5 w-5 ${color.fg}`} />
              </div>
              <TrendingUp className="h-4 w-4 text-emerald-500" />
            </div>
            <h3 className="font-medium text-gray-600 dark:text-gray-400 mb-1">
              {card.label}
            </h3>
            <p className="text-2xl font-bold text-gray-900 dark:text-gray-100">
              {card.value}
            </p>
            {card.hint && (
              <p className="mt-1 text-sm text-gray-500 dark:text-gray-400">
                {card.hint}
              </p>
            )}
          </TagName>
        );
      })}
    </div>
  );
}
