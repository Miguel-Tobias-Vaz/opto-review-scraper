"""Crawler para lojas com paginação tradicional (Kabum e Pichau)."""
from __future__ import annotations

import logging

from scraper.browser import (
    next_page,
    random_delay,
    random_mouse_move,
    random_scroll,
    scroll_page,
)
from scraper.config.settings import MAX_PRODUCTS_PER_PAGE
from scraper.crawlers.base import CrawlContext
from scraper.extractors.product_list import extract_product_cards
from scraper.utils.checkpoint import save_checkpoint


def crawl_paginated(
    ctx: CrawlContext,
    *,
    max_pages: int,
    start_page: int = 1,
) -> int:
    page_no = start_page

    while page_no <= max_pages:
        if ctx.limit_reached():
            logging.info(
                "Limite atingiu %s itens na categoria %s.",
                ctx.product_limit,
                ctx.category_name,
            )
            break

        logging.info("Listagem: pág %02d", page_no)
        save_checkpoint(
            checkpoint_file=ctx.checkpoint_file,
            store_name=ctx.store_name,
            category_name=ctx.category_name,
            mode=ctx.mode,
            page_no=page_no,
            scroll_pass=None,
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
            max_items=MAX_PRODUCTS_PER_PAGE,
        )
        if not products:
            logging.warning(
                "Nenhum produto encontrado na página. Possível seletor errado/bloqueio."
            )
            break

        for idx, product in enumerate(products, start=1):
            if ctx.limit_reached():
                break
            logging.info("pág %02d | item %02d", page_no, idx)
            ctx.accept(
                product,
                f"{ctx.store_name}_{ctx.category_name}_p{page_no:02d}_i{idx:02d}",
            )
            if len(ctx.done_links) % 5 == 0:
                save_checkpoint(
                    checkpoint_file=ctx.checkpoint_file,
                    store_name=ctx.store_name,
                    category_name=ctx.category_name,
                    mode=ctx.mode,
                    page_no=page_no,
                    scroll_pass=None,
                    collected_count=ctx.collected_total(),
                    done_links=ctx.done_links,
                )

        if ctx.limit_reached():
            ctx.flush()
            break
        if page_no >= max_pages:
            logging.info(
                "Limite de páginas atingido para %s: %s",
                ctx.store_name,
                max_pages,
            )
            break
        if not next_page(
            ctx.listing_page,
            store_module=ctx.store_module,
            current_page_no=page_no,
        ):
            break

        ctx.done_links.clear()
        ctx.skip_links.clear()
        page_no += 1
        random_delay()

    ctx.flush()
    return ctx.collected_in_category
