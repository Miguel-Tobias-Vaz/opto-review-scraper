"""Crawler para vitrines com carregamento progressivo (Terabyte)."""
from __future__ import annotations

import logging

from scraper.browser import random_delay, random_mouse_move, random_scroll, scroll_page
from scraper.config.settings import MAX_SCROLL_PASSES, SCROLL_STALL_LIMIT
from scraper.crawlers.base import CrawlContext
from scraper.extractors.product_list import extract_product_cards
from scraper.utils.checkpoint import save_checkpoint


def crawl_scroll(ctx: CrawlContext, *, start_pass: int = 1) -> int:
    stall = 0
    last_visible = 0
    passes = start_pass - 1

    while passes < MAX_SCROLL_PASSES and stall < SCROLL_STALL_LIMIT:
        if ctx.limit_reached():
            logging.info(
                "Limite atingiu %s itens na categoria %s.",
                ctx.product_limit,
                ctx.category_name,
            )
            break

        passes += 1
        logging.info("Terabyte scroll-pass %02d", passes)
        save_checkpoint(
            checkpoint_file=ctx.checkpoint_file,
            store_name=ctx.store_name,
            category_name=ctx.category_name,
            mode=ctx.mode,
            page_no=None,
            scroll_pass=passes,
            collected_count=ctx.collected_total(),
            done_links=ctx.done_links,
        )

        random_mouse_move(ctx.listing_page)
        random_scroll(ctx.listing_page)
        scroll_page(ctx.listing_page)
        random_delay()

        products = extract_product_cards(
            ctx.listing_page,
            store_module=ctx.store_module,
            max_items=None,
        )
        visible = len(products)
        logging.info("Produtos visíveis no DOM: %s", visible)
        stall = stall + 1 if visible <= last_visible else 0
        last_visible = visible

        for idx, product in enumerate(products, start=1):
            if ctx.limit_reached():
                break
            logging.info("scroll | item %02d", idx)
            ctx.accept(
                product,
                f"{ctx.store_name}_{ctx.category_name}_scroll{passes:02d}_i{idx:02d}",
            )

        ctx.flush()

    return ctx.collected_in_category
