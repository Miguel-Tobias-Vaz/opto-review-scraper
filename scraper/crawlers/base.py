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
    seen_in_category: set[str] = field(default_factory=set)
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

        self.seen_in_category.add(link)
        self.seen_for_reconcile.add(_normalize_product_link(link))
        if self.process_card(product, link, tag, self.seen_in_category):
            self.collected_in_category += 1

