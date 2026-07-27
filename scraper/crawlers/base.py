"""Contratos compartilhados pelas estratégias de navegação de listagem."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Optional

from scraper.utils.helpers import _normalize_product_link

ProcessCard = Callable[[dict, str, str, set[str]], bool]


@dataclass
class CrawlContext:
    store_name: str
    category_name: str
    mode: str
    listing_page: object
    store_module: object
    checkpoint_file: str
    product_limit: Optional[int]
    process_card: ProcessCard
    flush: Callable[[], None]
    collected_total: Callable[[], int]
    seen_for_reconcile: set[str]
    sold_out_links: set[str] = field(default_factory=set)
    on_sold_out: Optional[Callable[[], None]] = None
    seen_in_category: set[str] = field(default_factory=set)
    # Links já processados (retomada fina dentro da mesma página/scroll)
    skip_links: set[str] = field(default_factory=set)
    done_links: set[str] = field(default_factory=set)
    collected_in_category: int = 0

    def limit_reached(self) -> bool:
        return (
            self.product_limit is not None
            and self.collected_in_category >= self.product_limit
        )

    def accept(self, product: dict, tag: str) -> None:
        link = product.get("link")
        if not link or link in self.seen_in_category:
            return

        norm = _normalize_product_link(link)
        self.seen_in_category.add(link)

        # Retomada: já feito nesta página — conta para estoque, não reprocessa
        if norm in self.skip_links:
            self.seen_for_reconcile.add(norm)
            self.done_links.add(norm)
            return

        # Esgotados: não coletam, não entram no “visto disponível” da reconciliação
        if product.get("esgotado"):
            self.sold_out_links.add(norm)
            self.done_links.add(norm)
            if self.on_sold_out:
                self.on_sold_out()
            if len(self.sold_out_links) >= 50:
                self.flush()
            return

        self.seen_for_reconcile.add(norm)
        if self.process_card(product, link, tag, self.seen_in_category):
            self.collected_in_category += 1
        self.done_links.add(norm)
