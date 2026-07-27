import { Package, Tag, Store, ClipboardList, TrendingUp, GitCompare } from "lucide-react";
import type { Produto } from "../../lib/supabase";
import type { StoreInventory } from "../../lib/scraperApi";
import { STORE_LABELS, num } from "../../lib/format";
import { countMultiStoreGroups } from "./MultiStoreMatches";

const CARD_COLORS = [
  { bg: "bg-neutral-100 dark:bg-neutral-900", fg: "text-neutral-900 dark:text-white" },
  { bg: "bg-neutral-100 dark:bg-neutral-900", fg: "text-neutral-700 dark:text-neutral-200" },
  { bg: "bg-neutral-100 dark:bg-neutral-900", fg: "text-neutral-600 dark:text-neutral-300" },
  { bg: "bg-neutral-100 dark:bg-neutral-900", fg: "text-neutral-800 dark:text-neutral-100" },
  { bg: "bg-neutral-100 dark:bg-neutral-900", fg: "text-neutral-500 dark:text-neutral-400" },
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
            className={`p-6 rounded-xl border border-neutral-200 dark:border-neutral-800 bg-white dark:bg-neutral-950 shadow-sm hover:shadow-md transition-shadow text-left ${
              interactive ? "cursor-pointer focus:outline-none focus:ring-2 focus:ring-white" : ""
            }`}
          >
            <div className="flex items-center justify-between mb-4">
              <div className={`p-2 rounded-lg ${color.bg}`}>
                <Icon className={`h-5 w-5 ${color.fg}`} />
              </div>
              <TrendingUp className="h-4 w-4 text-neutral-400" />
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
